import datetime as dt
import io
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ["LIBRETA_DB"] = str(Path(tempfile.mkdtemp()) / "prueba.sqlite3")
os.environ["LIBRETA_MODO"] = "nube"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import bd  # noqa: E402
from app.main import app  # noqa: E402

H = {"X-Libreta": "1"}
URL = "https://testserver"


@pytest.fixture(scope="module")
def dueno():
    c = TestClient(app, base_url=URL)
    r = c.post("/api/registro", json={"negocio": "Abarrotes Demo", "giro": "Abarrotes", "nombre": "Doña Lupe",
                                      "correo": "lupe@demo.mx", "contrasena": "clave-dueno-1"}, headers=H)
    assert r.status_code == 200, r.text
    c.post("/api/usuarios", json={"nombre": "Beto Cajero", "correo": "beto@demo.mx", "rol": "cajero", "contrasena": "clave-cajero-1"}, headers=H)
    return c


@pytest.fixture(scope="module")
def cajero(dueno):
    c = TestClient(app, base_url=URL)
    assert c.post("/api/sesion", json={"correo": "beto@demo.mx", "contrasena": "clave-cajero-1"}, headers=H).status_code == 200
    return c


@pytest.fixture(scope="module")
def productos(dueno):
    prov = dueno.post("/api/proveedores", json={"nombre": "Distribuidora Demo", "contacto": "Toño", "telefono": "2871112233",
                                                "dias_entrega": 2}, headers=H).json()["id"]
    ids = {}
    for nombre, precio, costo, exist, unidad in [("Refresco 600 ml", 20, 13, 24, "pieza"), ("Queso fresco", 160, 110, 5, "kg"),
                                                 ("Jabón", 25, 26, 10, "pieza"), ("Recarga", 50, 47, 0, "servicio")]:
        r = dueno.post("/api/productos", json={"nombre": nombre, "precio": precio, "costo": costo, "existencia": exist, "unidad": unidad,
                                               "proveedor_id": prov, "codigo": f"75{len(ids):010d}"}, headers=H)
        assert r.status_code == 200, r.text
        ids[nombre] = r.json()["id"]
    ids["_prov"] = prov
    return ids


def test_csrf_y_permisos(cajero):
    c = TestClient(app, base_url=URL)
    assert c.post("/api/sesion", json={}).status_code == 403
    assert cajero.get("/api/pulso", ).status_code == 403
    assert cajero.post("/api/productos", json={"nombre": "x", "precio": 1}, headers=H).status_code == 403


def test_venta_y_corte_a_ciegas(dueno, cajero, productos):
    r = cajero.post("/api/ventas", json={"lineas": [{"producto_id": productos["Refresco 600 ml"], "cantidad": 2}],
                                         "pagos": {"efectivo": 100}}, headers=H)
    assert r.status_code == 409  # sin caja abierta
    assert cajero.post("/api/turnos", json={"fondo": 500}, headers=H).status_code == 200
    r = cajero.post("/api/ventas", json={"lineas": [{"producto_id": productos["Refresco 600 ml"], "cantidad": 2},
                                                    {"producto_id": productos["Queso fresco"], "cantidad": 0.75}],
                                         "pagos": {"efectivo": 200}}, headers=H)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["total"] == 160.0 and v["cambio"] == 40.0
    # no se pueden vender piezas fraccionadas
    r = cajero.post("/api/ventas", json={"lineas": [{"producto_id": productos["Refresco 600 ml"], "cantidad": 1.5}],
                                         "pagos": {"efectivo": 100}}, headers=H)
    assert r.status_code == 422
    t = cajero.get("/api/turnos/actual").json()
    assert t["esperado"] is None and t["resumen"]["esperado"] is None    # el cajero no ve cuánto debe haber
    assert dueno.get("/api/turnos/actual").json()["resumen"]["esperado"] == 660.0
    prods = {x["nombre"]: x for x in dueno.get("/api/productos").json()}
    assert prods["Refresco 600 ml"]["existencia"] == 22 and prods["Queso fresco"]["existencia"] == 4.25
    assert cajero.get("/api/productos").json()[0]["costo"] is None       # el cajero no ve costos


def test_descuento_y_cancelacion_necesitan_autorizacion(dueno, cajero, productos):
    linea = [{"producto_id": productos["Refresco 600 ml"], "cantidad": 5}]
    r = cajero.post("/api/ventas", json={"lineas": linea, "descuento": 30, "pagos": {"efectivo": 70}}, headers=H)
    assert r.status_code == 409 and "autorización" in r.json()["detail"]
    r = cajero.post("/api/ventas", json={"lineas": linea, "descuento": 30, "pagos": {"efectivo": 70},
                                         "autoriza": {"correo": "lupe@demo.mx", "contrasena": "mala"}}, headers=H)
    assert r.status_code == 403
    r = cajero.post("/api/ventas", json={"lineas": linea, "descuento": 30, "pagos": {"efectivo": 70},
                                         "autoriza": {"correo": "lupe@demo.mx", "contrasena": "clave-dueno-1"}}, headers=H)
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    assert cajero.post(f"/api/ventas/{vid}/cancelar", json={"motivo": "se equivocó"}, headers=H).status_code == 409
    r = dueno.post(f"/api/ventas/{vid}/cancelar", json={"motivo": "El cliente devolvió los refrescos"}, headers=H)
    assert r.status_code == 200
    prods = {x["nombre"]: x for x in dueno.get("/api/productos").json()}
    assert prods["Refresco 600 ml"]["existencia"] == 22                 # regresó al inventario
    with pytest.raises(sqlite3.DatabaseError):
        with bd().tx() as cx:
            cx.execute("DELETE FROM ventas")
    pulso = dueno.get("/api/pulso").json()
    assert pulso["alertas"]["cancelaciones"][0]["motivo"].startswith("El cliente")
    assert pulso["alertas"]["descuentos_autorizados"][0]["autorizo"] == "Doña Lupe"


def test_fiado_limite_y_estado_de_cuenta(dueno, cajero, productos):
    cl = dueno.post("/api/clientes", json={"nombre": "Don Chema", "telefono": "287 555 0101", "limite_credito": 300}, headers=H).json()["id"]
    linea = [{"producto_id": productos["Refresco 600 ml"], "cantidad": 10}]
    r = cajero.post("/api/ventas", json={"lineas": linea, "pagos": {"fiado": 200}}, headers=H)
    assert r.status_code == 422                                         # falta elegir cliente
    r = cajero.post("/api/ventas", json={"lineas": linea, "cliente_id": cl, "pagos": {"fiado": 200}}, headers=H)
    assert r.status_code == 200, r.text
    r = cajero.post("/api/ventas", json={"lineas": linea, "cliente_id": cl, "pagos": {"fiado": 200}}, headers=H)
    assert r.status_code == 409                                         # pasaría el límite de 300
    assert cajero.post(f"/api/clientes/{cl}/abonos", json={"monto": 50, "metodo": "efectivo"}, headers=H).json()["saldo"] == 150.0
    lista = {x["nombre"]: x for x in dueno.get("/api/clientes").json()}
    token = lista["Don Chema"]["token"]
    pub = TestClient(app, base_url=URL).get(f"/api/publico/cuenta/{token}").json()
    assert pub["saldo"] == 150.0 and pub["negocio"]["nombre"] == "Abarrotes Demo" and len(pub["movimientos"]) == 2
    assert TestClient(app, base_url=URL).get("/api/publico/cuenta/" + "x" * 40).status_code == 404


def test_compra_costo_promedio_y_avisos(dueno, productos):
    r = dueno.post("/api/compras", json={"proveedor_id": productos["_prov"], "factura": "A-123",
                                         "lineas": [{"producto_id": productos["Refresco 600 ml"], "cantidad": 12, "costo": 15}]}, headers=H)
    assert r.status_code == 200, r.text
    assert any("subió" in a for a in r.json()["avisos"])
    prods = {x["nombre"]: x for x in dueno.get("/api/productos").json()}
    ref = prods["Refresco 600 ml"]
    # 12 en existencia a $13 + 12 a $15 = $14 promedio
    assert ref["existencia"] == 24 and ref["costo"] == pytest.approx(14.0)
    r = dueno.post("/api/compras", json={"lineas": [{"producto_id": productos["Jabón"], "cantidad": 1, "costo": 26}]}, headers=H)
    assert any("perdiendo" in a for a in r.json()["avisos"])


def test_pedido_sugerido_y_pulso(dueno, productos):
    with bd().tx() as cx:
        # historial: 3 quesos por día durante 28 días
        nid = cx.execute("SELECT id FROM negocios").fetchone()[0]
        uid = cx.execute("SELECT id FROM usuarios WHERE rol='dueno'").fetchone()[0]
        hoy = dt.date.today()
        for k in range(1, 29):
            vid = f"hist{k}"
            m = (hoy - dt.timedelta(days=k)).isoformat() + "T13:00:00"
            cx.execute("INSERT INTO ventas (id, negocio_id, folio, momento, usuario_id, subtotal, total, costo, efectivo) VALUES (?,?,?,?,?,?,?,?,?)",
                       (vid, nid, 1000 + k, m, uid, 48000, 48000, 33000, 48000))
            cx.execute("INSERT INTO venta_lineas (venta_id, producto_id, nombre, cantidad, precio, importe, costo) VALUES (?,?,?,?,?,?,?)",
                       (vid, productos["Queso fresco"], "Queso fresco", 3, 16000, 48000, 11000))
    grupos = dueno.get("/api/pedidos-sugeridos").json()
    g = next(x for x in grupos if x["proveedor"] and x["proveedor"]["nombre"] == "Distribuidora Demo")
    queso = next(x for x in g["productos"] if x["nombre"] == "Queso fresco")
    # vendió 84.75 kg en 28 días; entrega en 2 días + 14 de cobertura, menos los 4.25 kg que hay
    assert queso["estado"] == "pedir_ya" and queso["pedir"] == pytest.approx(84.75 / 28 * 16 - 4.25, abs=0.1)
    assert "Queso fresco" in g["texto"] and "Toño" in g["texto"]
    p = dueno.get("/api/pulso").json()
    assert p["hoy"]["tickets"] >= 1 and p["mes"]["ventas"] > 0
    assert len(p["calor"]) == 7 and len(p["calor"][0]) == 24
    assert any(h["tipo"] == "pedir" for h in p["hacer"])


def test_conteo_merma_y_bitacora(dueno, productos):
    r = dueno.post(f"/api/productos/{productos['Jabón']}/ajuste", json={"tipo": "merma", "cantidad": 1, "motivo": ""}, headers=H)
    assert r.status_code == 422
    r = dueno.post(f"/api/productos/{productos['Jabón']}/ajuste", json={"tipo": "merma", "cantidad": 1, "motivo": "Se rompió"}, headers=H)
    assert r.json()["diferencia"] == -1
    r = dueno.post(f"/api/productos/{productos['Jabón']}/ajuste", json={"tipo": "conteo", "cantidad": 7, "motivo": "conteo semanal"}, headers=H)
    assert r.json()["existencia"] == 7
    b = dueno.get("/api/bitacora").json()
    assert b["verificacion"]["integra"] and any(e["accion"] == "inventario_merma" for e in b["eventos"])


def test_corte_gastos_y_reporte(dueno, cajero, productos):
    assert cajero.post("/api/gastos", json={"categoria": "Otros", "concepto": "Garrafón", "monto": 40}, headers=H).status_code == 200
    esperado = dueno.get("/api/turnos/actual").json()["resumen"]["esperado"]
    billetes = {"500": 1, "200": 1, "20": 1, "10": 1}                # contó $730
    r = cajero.post("/api/turnos/cerrar", json={"desglose": billetes}, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["diferencia"] == pytest.approx(730 - esperado)
    periodo = dt.date.today().isoformat()[:7]
    rep = dueno.get(f"/api/reportes/{periodo}").json()
    assert rep["ventas"] > 0 and rep["utilidad_bruta"] > 0 and rep["cancelaciones"]["n"] == 1
    x = dueno.get(f"/api/reportes/{periodo}/excel")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    from openpyxl import load_workbook
    assert {"Ventas por día", "Tickets", "Gastos", "Compras", "Resultado"} <= set(load_workbook(io.BytesIO(x.content)).sheetnames)


def test_importar_productos(dueno):
    csv_ = "Nombre;Precio;Costo;Existencia;Código;Unidad\nAzúcar;32;25;10;7501;kg\nRefresco 600 ml;21;14;0;;pz\nSin precio;;1;1;;\n"
    r = dueno.post("/api/productos/importar", files={"archivo": ("lista.csv", csv_.encode("utf-8"), "text/csv")}, headers=H)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["nuevos"] == 1 and j["actualizados"] == 1 and len(j["errores"]) == 1
    busca = dueno.get("/api/productos/buscar?q=7501").json()
    assert busca[0]["nombre"] == "Azúcar" and busca[0]["unidad"] == "kg"
