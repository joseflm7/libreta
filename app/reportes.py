"""Reporte del mes: estado de resultados sencillo y el archivo para el contador."""
from __future__ import annotations

import datetime as dt
import io
import re
from collections import defaultdict

from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

MONEDA = '"$"#,##0.00;[Red]-"$"#,##0.00'


def _rango(periodo: str) -> tuple[str, str]:
    if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", periodo):
        raise HTTPException(422, "El periodo debe ser AAAA-MM.")
    a, m = map(int, periodo.split("-"))
    return f"{periodo}-01", dt.date(a + (m == 12), m % 12 + 1, 1).isoformat()


def mes(cx, nid: str, periodo: str) -> dict:
    ini, fin = _rango(periodo)
    v = cx.execute("SELECT COUNT(*) n, COALESCE(SUM(total),0) t, COALESCE(SUM(costo),0) k, COALESCE(SUM(descuento),0) d, "
                   "COALESCE(SUM(efectivo-cambio),0) ef, COALESCE(SUM(tarjeta),0) tj, COALESCE(SUM(transferencia),0) tr, COALESCE(SUM(fiado),0) fi "
                   "FROM ventas WHERE negocio_id=? AND estado='vigente' AND momento>=? AND momento<?", (nid, ini, fin)).fetchone()
    canc = cx.execute("SELECT COUNT(*), COALESCE(SUM(total),0) FROM ventas WHERE negocio_id=? AND estado='cancelada' AND momento>=? AND momento<?",
                      (nid, ini, fin)).fetchone()
    gastos = defaultdict(int)
    for r in cx.execute("SELECT categoria, SUM(monto) m FROM gastos WHERE negocio_id=? AND momento>=? AND momento<? GROUP BY categoria",
                        (nid, ini, fin)):
        gastos[r["categoria"]] += r["m"]
    # pagos a proveedores en efectivo ya están en compras (costo de lo vendido): no se cuentan dos veces como gasto
    gastos_operacion = {k: m for k, m in gastos.items() if k != "Pago a proveedor (caja)"}
    total_gastos = sum(gastos_operacion.values())
    mermas = cx.execute("SELECT COALESCE(SUM(-cantidad*costo),0) FROM movimientos WHERE negocio_id=? AND tipo IN ('merma','ajuste') "
                        "AND momento>=? AND momento<?", (nid, ini, fin)).fetchone()[0]
    abonos = cx.execute("SELECT COALESCE(SUM(monto),0) FROM abonos WHERE negocio_id=? AND momento>=? AND momento<?", (nid, ini, fin)).fetchone()[0]
    compras = cx.execute("SELECT COALESCE(SUM(total),0) FROM compras WHERE negocio_id=? AND momento>=? AND momento<?", (nid, ini, fin)).fetchone()[0]
    diario = [dict(r) for r in cx.execute(
        "SELECT substr(momento,1,10) dia, COUNT(*) tickets, SUM(total) ventas, SUM(costo) costo, SUM(efectivo-cambio) efectivo, SUM(tarjeta) tarjeta, "
        "SUM(transferencia) transferencia, SUM(fiado) fiado FROM ventas WHERE negocio_id=? AND estado='vigente' AND momento>=? AND momento<? "
        "GROUP BY dia ORDER BY dia", (nid, ini, fin))]
    categorias = [dict(r) for r in cx.execute(
        "SELECT COALESCE(p.categoria,'Venta libre') categoria, SUM(l.importe) venta, SUM(l.importe - l.costo*l.cantidad) utilidad "
        "FROM venta_lineas l JOIN ventas v ON v.id=l.venta_id LEFT JOIN productos p ON p.id=l.producto_id "
        "WHERE v.negocio_id=? AND v.estado='vigente' AND v.momento>=? AND v.momento<? GROUP BY 1 ORDER BY venta DESC", (nid, ini, fin))]
    cajeros = [dict(r) for r in cx.execute(
        "SELECT u.nombre, COUNT(*) tickets, SUM(v.total) ventas, SUM(CASE WHEN v.estado='cancelada' THEN 1 ELSE 0 END) canceladas "
        "FROM ventas v JOIN usuarios u ON u.id=v.usuario_id WHERE v.negocio_id=? AND v.momento>=? AND v.momento<? GROUP BY u.nombre",
        (nid, ini, fin))]
    utilidad_bruta = v["t"] - v["k"]
    return {
        "periodo": periodo, "tickets": v["n"], "ventas": v["t"], "costo": v["k"], "utilidad_bruta": utilidad_bruta,
        "margen": round(utilidad_bruta / v["t"] * 100, 1) if v["t"] else 0, "descuentos": v["d"],
        "gastos": dict(sorted(gastos_operacion.items(), key=lambda x: -x[1])), "total_gastos": total_gastos, "mermas": round(mermas),
        "utilidad_neta": utilidad_bruta - total_gastos - round(mermas),
        "metodos": {"efectivo": v["ef"], "tarjeta": v["tj"], "transferencia": v["tr"], "fiado": v["fi"]},
        "iva_estimado": round(v["t"] - v["t"] / 1.16), "cancelaciones": {"n": canc[0], "total": canc[1]},
        "abonos": abonos, "compras": compras, "diario": diario, "categorias": categorias, "cajeros": cajeros,
    }


def publico(r: dict) -> dict:
    p = lambda x: round((x or 0) / 100, 2)
    out = dict(r)
    for k in ("ventas", "costo", "utilidad_bruta", "descuentos", "total_gastos", "mermas", "utilidad_neta", "iva_estimado", "abonos", "compras"):
        out[k] = p(r[k])
    out["gastos"] = {k: p(v) for k, v in r["gastos"].items()}
    out["metodos"] = {k: p(v) for k, v in r["metodos"].items()}
    out["cancelaciones"] = {"n": r["cancelaciones"]["n"], "total": p(r["cancelaciones"]["total"])}
    out["diario"] = [{**d, **{k: p(d[k]) for k in ("ventas", "costo", "efectivo", "tarjeta", "transferencia", "fiado")}} for d in r["diario"]]
    out["categorias"] = [{**d, "venta": p(d["venta"]), "utilidad": p(d["utilidad"])} for d in r["categorias"]]
    out["cajeros"] = [{**d, "ventas": p(d["ventas"])} for d in r["cajeros"]]
    return out


def excel(cx, nid: str, negocio: dict, periodo: str, r: dict) -> bytes:
    """Libro para el contador: ventas por día y forma de pago, ventas con detalle, gastos y compras."""
    ini, fin = _rango(periodo)
    wb = Workbook()
    p = lambda x: round((x or 0) / 100, 2)
    azul = PatternFill("solid", fgColor="1F3A5F")

    def hoja(ws, titulo, columnas, filas, moneda_desde=None):
        ws["A1"] = titulo
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = f"{negocio['nombre']} · {negocio['rfc'] or 'RFC sin capturar'} · {periodo}"
        for i, col in enumerate(columnas, 1):
            celda = ws.cell(row=4, column=i, value=col)
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = azul
            ws.column_dimensions[get_column_letter(i)].width = max(14, len(col) + 4)
        for j, fila in enumerate(filas, 5):
            for i, val in enumerate(fila, 1):
                celda = ws.cell(row=j, column=i, value=val)
                if moneda_desde and i >= moneda_desde and isinstance(val, (int, float)):
                    celda.number_format = MONEDA
        if filas and moneda_desde:
            tot = len(filas) + 5
            ws.cell(row=tot, column=1, value="Total").font = Font(bold=True)
            for i in range(moneda_desde, len(columnas) + 1):
                L = get_column_letter(i)
                celda = ws.cell(row=tot, column=i, value=f"=SUM({L}5:{L}{tot - 1})")
                celda.number_format = MONEDA
                celda.font = Font(bold=True)
        ws.freeze_panes = "A5"

    ws = wb.active
    ws.title = "Ventas por día"
    hoja(ws, "Ventas por día y forma de pago", ["Día", "Tickets", "Efectivo", "Tarjeta", "Transferencia", "Fiado", "Total", "Base sin IVA (16 %)", "IVA (16 %)"],
         [[d["dia"], d["tickets"], p(d["efectivo"]), p(d["tarjeta"]), p(d["transferencia"]), p(d["fiado"]), p(d["ventas"]),
           round(p(d["ventas"]) / 1.16, 2), round(p(d["ventas"]) - p(d["ventas"]) / 1.16, 2)] for d in r["diario"]], 3)
    ws.cell(row=len(r["diario"]) + 7, column=1,
            value="El IVA se estima suponiendo precios con IVA al 16 %. Productos exentos o a tasa 0 los ajusta tu contador.").font = Font(italic=True)

    ws2 = wb.create_sheet("Tickets")
    filas = []
    for t in cx.execute("SELECT v.folio, v.momento, v.total, v.efectivo-v.cambio ef, v.tarjeta, v.transferencia, v.fiado, v.estado, v.motivo, "
                        "u.nombre, cl.nombre cliente FROM ventas v JOIN usuarios u ON u.id=v.usuario_id LEFT JOIN clientes cl ON cl.id=v.cliente_id "
                        "WHERE v.negocio_id=? AND v.momento>=? AND v.momento<? ORDER BY v.folio", (nid, ini, fin)):
        filas.append([t["folio"], t["momento"].replace("T", " "), t["nombre"], t["cliente"] or "Público en general", t["estado"], t["motivo"],
                      p(t["ef"]), p(t["tarjeta"]), p(t["transferencia"]), p(t["fiado"]), p(t["total"])])
    hoja(ws2, "Tickets del mes", ["Folio", "Fecha y hora", "Cajero", "Cliente", "Estado", "Motivo de cancelación", "Efectivo", "Tarjeta",
                                  "Transferencia", "Fiado", "Total"], filas, 7)

    ws3 = wb.create_sheet("Gastos")
    hoja(ws3, "Gastos del mes", ["Fecha", "Categoría", "Concepto", "Forma de pago", "Monto"],
         [[g["momento"][:10], g["categoria"], g["concepto"], g["metodo"], p(g["monto"])] for g in cx.execute(
             "SELECT * FROM gastos WHERE negocio_id=? AND momento>=? AND momento<? ORDER BY momento", (nid, ini, fin))], 5)

    ws4 = wb.create_sheet("Compras")
    hoja(ws4, "Compras a proveedores", ["Fecha", "Proveedor", "Factura", "Pagada", "Total"],
         [[x["momento"][:10], x["proveedor"] or "", x["factura"], "Sí" if x["pagada"] else "No", p(x["total"])] for x in cx.execute(
             "SELECT c.*, pr.nombre proveedor FROM compras c LEFT JOIN proveedores pr ON pr.id=c.proveedor_id WHERE c.negocio_id=? "
             "AND c.momento>=? AND c.momento<? ORDER BY c.momento", (nid, ini, fin))], 5)

    ws5 = wb.create_sheet("Resultado")
    ws5["A1"] = f"Resultado de {periodo}"
    ws5["A1"].font = Font(bold=True, size=13)
    renglones = [("Ventas", p(r["ventas"])), ("Costo de lo vendido", -p(r["costo"])), ("Utilidad bruta", p(r["utilidad_bruta"]))]
    renglones += [(f"Gasto: {k}", -p(v)) for k, v in r["gastos"].items()]
    renglones += [("Mermas y ajustes de inventario", -p(r["mermas"])), ("Utilidad del mes", p(r["utilidad_neta"]))]
    for i, (t, v) in enumerate(renglones, 3):
        ws5.cell(row=i, column=1, value=t).font = Font(bold=t.startswith("Utilidad"))
        celda = ws5.cell(row=i, column=2, value=v)
        celda.number_format = MONEDA
        celda.font = Font(bold=t.startswith("Utilidad"))
    ws5.column_dimensions["A"].width = 42
    ws5.column_dimensions["B"].width = 18
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
