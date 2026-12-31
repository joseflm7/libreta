"""El pulso del negocio: lo que el dueño necesita saber hoy, calculado de las ventas, el inventario y la caja.

Todo el dinero va en centavos (enteros). Las fechas son hora local del negocio (America/Mexico_City).
"""
from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict

DIAS_VELOCIDAD = 28          # ventana para medir qué tan rápido se vende cada producto
COBERTURA = 14               # días de venta que debe cubrir un pedido, además del tiempo de entrega
DIAS_SIN_MOVIMIENTO = 30


def _f(d: dt.date) -> str:
    return d.isoformat()


def velocidades(c, nid: str, hoy: dt.date) -> dict[str, float]:
    """Unidades vendidas por día de cada producto en los últimos 28 días."""
    desde = _f(hoy - dt.timedelta(days=DIAS_VELOCIDAD))
    return {r["producto_id"]: r["q"] / DIAS_VELOCIDAD for r in c.execute(
        "SELECT l.producto_id, SUM(l.cantidad) q FROM venta_lineas l JOIN ventas v ON v.id=l.venta_id "
        "WHERE v.negocio_id=? AND v.estado='vigente' AND v.momento>=? AND l.producto_id IS NOT NULL GROUP BY l.producto_id",
        (nid, desde))}


def inventario(c, nid: str, hoy: dt.date) -> list[dict]:
    """Cada producto con su velocidad, días de inventario, si hay que pedir y cuánto."""
    vel = velocidades(c, nid, hoy)
    ult = {r["producto_id"]: r["m"] for r in c.execute(
        "SELECT l.producto_id, MAX(v.momento) m FROM venta_lineas l JOIN ventas v ON v.id=l.venta_id "
        "WHERE v.negocio_id=? AND v.estado='vigente' GROUP BY l.producto_id", (nid,))}
    prov = {r["id"]: dict(r) for r in c.execute("SELECT * FROM proveedores WHERE negocio_id=?", (nid,))}
    salida = []
    for p in c.execute("SELECT * FROM productos WHERE negocio_id=? AND activo=1", (nid,)):
        p = dict(p)
        v = vel.get(p["id"], 0.0)
        p["por_dia"] = round(v, 3)
        p["ultima_venta"] = ult.get(p["id"])
        entrega = prov.get(p["proveedor_id"], {}).get("dias_entrega", 3) if p["proveedor_id"] else 3
        if not p["controla_inventario"] or p["unidad"] == "servicio":
            p.update(dias=None, pedir=0, estado="sin_control")
        else:
            dias = p["existencia"] / v if v > 0 else None
            objetivo = v * (entrega + COBERTURA)
            pedir = max(objetivo - p["existencia"], 0)
            if p["unidad"] == "pieza":
                pedir = math.ceil(pedir)
            else:
                pedir = round(pedir, 1)
            if p["existencia"] <= 0:
                estado = "agotado"
            elif (dias is not None and dias <= entrega + 2) or (p["minimo"] and p["existencia"] <= p["minimo"]):
                estado = "pedir_ya"
            elif dias is not None and dias <= entrega + 7:
                estado = "pronto"
            else:
                estado = "bien"
            if estado in ("bien",) and p["minimo"] and p["existencia"] <= p["minimo"]:
                estado = "pedir_ya"
            if estado in ("agotado", "pedir_ya") and pedir == 0:
                pedir = max(math.ceil(p["minimo"] * 2 - p["existencia"]), 1) if p["unidad"] == "pieza" else max(p["minimo"] * 2 - p["existencia"], 1)
            p.update(dias=round(dias, 1) if dias is not None else None, pedir=pedir if estado != "bien" else 0, estado=estado,
                     entrega=entrega)
        limite = _f(hoy - dt.timedelta(days=DIAS_SIN_MOVIMIENTO))
        p["detenido"] = bool(p["controla_inventario"] and p["existencia"] > 0 and (p["ultima_venta"] or "0") < limite
                             and p["creado"][:10] < limite)
        p["dinero"] = round(p["existencia"] * p["costo"])
        p["margen"] = round((p["precio"] - p["costo"]) / p["precio"] * 100, 1) if p["precio"] else 0
        salida.append(p)
    return salida


def pedidos_sugeridos(c, nid: str, hoy: dt.date) -> list[dict]:
    """Agrupa por proveedor lo que hay que pedir, con el texto listo para WhatsApp."""
    inv = inventario(c, nid, hoy)
    prov = {r["id"]: dict(r) for r in c.execute("SELECT * FROM proveedores WHERE negocio_id=? AND activo=1", (nid,))}
    negocio = c.execute("SELECT nombre FROM negocios WHERE id=?", (nid,)).fetchone()[0]
    grupos = defaultdict(list)
    for p in inv:
        if p["estado"] in ("agotado", "pedir_ya", "pronto") and p["pedir"]:
            grupos[p["proveedor_id"] or ""].append(p)
    salida = []
    for pid, prods in grupos.items():
        pr = prov.get(pid)
        prods.sort(key=lambda p: (p["estado"] != "agotado", p["dias"] if p["dias"] is not None else 9999))
        lineas = [f"• {p['pedir']:g} {'kg' if p['unidad'] == 'kg' else 'L' if p['unidad'] == 'litro' else 'pzas'} de {p['nombre']}" for p in prods]
        texto = f"Hola{', ' + pr['contacto'] if pr and pr['contacto'] else ''}, de parte de {negocio}. Quiero hacer este pedido:\n" + \
            "\n".join(lineas) + "\n¿Me confirma disponibilidad y precio? Gracias."
        salida.append({
            "proveedor": pr, "productos": [{k: p[k] for k in ("id", "nombre", "existencia", "por_dia", "dias", "pedir", "estado", "costo", "unidad")}
                                          for p in prods],
            "costo_estimado": round(sum(p["pedir"] * p["costo"] for p in prods)), "texto": texto,
        })
    salida.sort(key=lambda g: (g["proveedor"] is None, -sum(1 for p in g["productos"] if p["estado"] == "agotado")))
    return salida


def _ventas(c, nid: str, desde: str, hasta: str) -> dict:
    r = c.execute("SELECT COUNT(*) n, COALESCE(SUM(total),0) t, COALESCE(SUM(costo),0) k, COALESCE(SUM(fiado),0) f, "
                  "COALESCE(SUM(descuento),0) d FROM ventas WHERE negocio_id=? AND estado='vigente' AND momento>=? AND momento<?",
                  (nid, desde, hasta)).fetchone()
    return {"tickets": r["n"], "ventas": r["t"], "costo": r["k"], "utilidad": r["t"] - r["k"], "fiado": r["f"], "descuentos": r["d"],
            "ticket_promedio": round(r["t"] / r["n"]) if r["n"] else 0}


def saldos_clientes(c, nid: str, hoy: dt.date, dias_credito: int) -> list[dict]:
    """Saldo de fiado de cada cliente y desde cuándo debe (lo más viejo sin cubrir)."""
    salida = []
    for cl in c.execute("SELECT * FROM clientes WHERE negocio_id=? AND activo=1", (nid,)):
        cargos = [dict(r) for r in c.execute("SELECT momento, fiado FROM ventas WHERE cliente_id=? AND estado='vigente' AND fiado>0 "
                                             "ORDER BY momento", (cl["id"],))]
        abonado = c.execute("SELECT COALESCE(SUM(monto),0) FROM abonos WHERE cliente_id=?", (cl["id"],)).fetchone()[0]
        total = sum(x["fiado"] for x in cargos)
        saldo = total - abonado
        # las deudas más viejas se pagan primero
        resto, desde = abonado, None
        for x in cargos:
            if resto >= x["fiado"]:
                resto -= x["fiado"]
            else:
                desde = x["momento"][:10]
                break
        dias = (hoy - dt.date.fromisoformat(desde)).days if desde and saldo > 0 else 0
        ult = c.execute("SELECT MAX(momento) FROM abonos WHERE cliente_id=?", (cl["id"],)).fetchone()[0]
        salida.append({**dict(cl), "saldo": saldo, "debe_desde": desde if saldo > 0 else None, "dias": dias,
                       "vencido": saldo > 0 and dias > dias_credito, "ultimo_abono": ult,
                       "disponible": max(cl["limite_credito"] - saldo, 0) if cl["limite_credito"] else None})
    return sorted(salida, key=lambda x: -x["saldo"])


def pulso(c, nid: str, hoy: dt.date, ahora: dt.datetime) -> dict:
    neg = dict(c.execute("SELECT * FROM negocios WHERE id=?", (nid,)).fetchone())
    d = lambda x: _f(x)
    manana = hoy + dt.timedelta(days=1)
    hoy_v = _ventas(c, nid, d(hoy), d(manana))
    # mismo día de la semana pasada, hasta la misma hora, para comparar parejo
    semana = hoy - dt.timedelta(days=7)
    hora = ahora.strftime("%H:%M:%S")
    sem_v = _ventas(c, nid, d(semana), f"{d(semana)}T{hora}")
    ini_mes = hoy.replace(day=1)
    mes_v = _ventas(c, nid, d(ini_mes), d(manana))
    ant_fin = ini_mes - dt.timedelta(days=1)
    ant_ini = ant_fin.replace(day=1)
    dia_equiv = min(hoy.day, ant_fin.day)
    mes_ant = _ventas(c, nid, d(ant_ini), d(ant_ini + dt.timedelta(days=dia_equiv)))
    gastos_mes = c.execute("SELECT COALESCE(SUM(monto),0) FROM gastos WHERE negocio_id=? AND momento>=? AND momento<?",
                           (nid, d(ini_mes), d(manana))).fetchone()[0]

    # horas pico: últimas 4 semanas, por día de la semana y hora
    calor = [[0] * 24 for _ in range(7)]
    for r in c.execute("SELECT momento, total FROM ventas WHERE negocio_id=? AND estado='vigente' AND momento>=? AND momento<?",
                       (nid, d(hoy - dt.timedelta(days=28)), d(hoy))):
        m = dt.datetime.fromisoformat(r["momento"][:19])
        calor[m.weekday()][m.hour] += r["total"]

    # qué deja dinero de verdad (no solo qué se vende más)
    top = [dict(r) for r in c.execute(
        "SELECT l.producto_id, l.nombre, SUM(l.cantidad) cantidad, SUM(l.importe) venta, SUM(l.importe - l.costo*l.cantidad) utilidad "
        "FROM venta_lineas l JOIN ventas v ON v.id=l.venta_id WHERE v.negocio_id=? AND v.estado='vigente' AND v.momento>=? "
        "GROUP BY l.producto_id, l.nombre ORDER BY utilidad DESC LIMIT 8", (nid, d(hoy - dt.timedelta(days=30))))]
    for t in top:
        t["utilidad"] = round(t["utilidad"])

    inv = inventario(c, nid, hoy)
    agotados = [p for p in inv if p["estado"] == "agotado" and p["por_dia"] > 0]
    pedir = [p for p in inv if p["estado"] in ("pedir_ya", "agotado")]
    detenidos = sorted([p for p in inv if p["detenido"]], key=lambda p: -p["dinero"])
    margen_bajo = [p for p in inv if p["precio"] and p["costo"] and p["margen"] < 10]
    saldos = saldos_clientes(c, nid, hoy, neg["dias_credito"])
    vencidos = [s for s in saldos if s["vencido"]]

    # antifraude: lo que el dueño debe ver aunque no esté
    hace7 = d(hoy - dt.timedelta(days=7))
    cancel = [dict(r) for r in c.execute(
        "SELECT v.folio, v.total, v.motivo, v.cancelada, u.nombre cajero, x.nombre quien FROM ventas v "
        "JOIN usuarios u ON u.id=v.usuario_id LEFT JOIN usuarios x ON x.id=v.cancelo "
        "WHERE v.negocio_id=? AND v.estado='cancelada' AND v.cancelada>=? ORDER BY v.cancelada DESC", (nid, hace7))]
    difs = [dict(r) for r in c.execute(
        "SELECT t.cerrado, t.diferencia, u.nombre FROM turnos t JOIN usuarios u ON u.id=t.cerro WHERE t.negocio_id=? AND t.cerrado>=? "
        "AND ABS(t.diferencia)>=1000 ORDER BY t.cerrado DESC", (nid, hace7))]
    desc_aut = [dict(r) for r in c.execute(
        "SELECT v.folio, v.descuento, v.total, u.nombre cajero, v.autorizo FROM ventas v JOIN usuarios u ON u.id=v.usuario_id "
        "WHERE v.negocio_id=? AND v.momento>=? AND v.autorizo IS NOT NULL", (nid, hace7))]
    mermas = c.execute("SELECT COALESCE(SUM(-cantidad*costo),0) FROM movimientos WHERE negocio_id=? AND tipo IN ('merma','ajuste') "
                       "AND cantidad<0 AND momento>=?", (nid, hace7)).fetchone()[0]

    # Qué hacer hoy: las acciones que más dinero mueven, en orden
    hacer = []
    if agotados:
        perdida = round(sum(p["por_dia"] * p["precio"] for p in agotados))
        hacer.append({"tipo": "pedir", "prioridad": 1, "texto": f"Se te acabaron {len(agotados)} producto(s) que sí se venden: "
                      + ", ".join(p["nombre"] for p in agotados[:3]) + ("…" if len(agotados) > 3 else "")
                      + f". Dejas de vender unos ${perdida / 100:,.0f} al día.", "ir": "compras"})
    elif pedir:
        hacer.append({"tipo": "pedir", "prioridad": 2, "texto": f"{len(pedir)} producto(s) se acaban antes de que llegue el siguiente pedido.",
                      "ir": "compras"})
    if vencidos:
        tot = sum(s["saldo"] for s in vencidos)
        hacer.append({"tipo": "cobrar", "prioridad": 2, "texto": f"{len(vencidos)} cliente(s) deben ${tot / 100:,.0f} de fiado con más de "
                      f"{neg['dias_credito']} días. Mándales su estado de cuenta.", "ir": "clientes"})
    if cancel:
        hacer.append({"tipo": "revisar", "prioridad": 2, "texto": f"Hubo {len(cancel)} venta(s) cancelada(s) esta semana por "
                      f"${sum(x['total'] for x in cancel) / 100:,.0f}. Revisa los motivos.", "ir": "pulso"})
    if difs:
        hacer.append({"tipo": "revisar", "prioridad": 2, "texto": f"{len(difs)} corte(s) de caja con diferencia de $10 o más esta semana.",
                      "ir": "caja"})
    if detenidos:
        din = sum(p["dinero"] for p in detenidos)
        hacer.append({"tipo": "liquidar", "prioridad": 3, "texto": f"Tienes ${din / 100:,.0f} detenidos en {len(detenidos)} producto(s) que no se "
                      f"venden hace más de {DIAS_SIN_MOVIMIENTO} días. Ponlos en oferta o no los vuelvas a pedir.", "ir": "productos"})
    if margen_bajo:
        hacer.append({"tipo": "precio", "prioridad": 3, "texto": f"{len(margen_bajo)} producto(s) dejan menos de 10 % de ganancia: "
                      + ", ".join(p["nombre"] for p in margen_bajo[:3]) + ". Revisa su precio.", "ir": "productos"})
    hacer.sort(key=lambda h: h["prioridad"])

    turno = c.execute("SELECT t.*, u.nombre FROM turnos t JOIN usuarios u ON u.id=t.abrio WHERE t.negocio_id=? AND t.cerrado IS NULL",
                      (nid,)).fetchone()
    return {
        "hoy": hoy_v, "semana_pasada": sem_v, "mes": {**mes_v, "gastos": gastos_mes, "neta": mes_v["utilidad"] - gastos_mes},
        "mes_anterior_mismo_dia": mes_ant, "calor": calor, "top": top, "hacer": hacer,
        "inventario": {"pedir": len(pedir), "agotados": len(agotados), "detenido": sum(p["dinero"] for p in detenidos),
                       "valor": sum(p["dinero"] for p in inv if p["controla_inventario"] and p["existencia"] > 0)},
        "fiado": {"total": sum(s["saldo"] for s in saldos if s["saldo"] > 0), "vencido": sum(s["saldo"] for s in vencidos),
                  "clientes": sum(1 for s in saldos if s["saldo"] > 0)},
        "alertas": {"cancelaciones": cancel, "diferencias": difs, "descuentos_autorizados": desc_aut, "mermas": round(mermas)},
        "turno": dict(turno) if turno else None,
    }
