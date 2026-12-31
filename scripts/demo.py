"""Base de demostración con datos 100 % ficticios: una tienda de abarrotes con 6 semanas de ventas.

Uso:  LIBRETA_DB=demo.sqlite3 python scripts/demo.py
Dueño: demo@libreta.mx / demostracion  ·  Cajero: caja@libreta.mx / cajero-demo
"""
from __future__ import annotations

import datetime as dt
import os
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("LIBRETA_DB", str(RAIZ / "demo.sqlite3"))
os.environ["LIBRETA_MODO"] = "local"

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402
from app.db import bd, nuevo_id  # noqa: E402
from app.tiempo import ahora  # noqa: E402

H = {"X-Libreta": "1"}
random.seed(7)

PROVEEDORES = [("Distribuidora Demo del Papaloapan", "Toño", "2870000001", 2), ("Lácteos Ficticios del Valle", "Marisol", "2870000002", 1),
               ("Bebidas Muestra SA", "Ramiro", "2870000003", 3), ("Abarrotera Ejemplo Mayoreo", "Lupita", "2870000004", 4)]
# nombre, categoría, unidad, precio, costo, existencia, proveedor, ventas por día
PRODUCTOS = [
    ("Refresco cola 600 ml", "Bebidas", "pieza", 20, 13.5, 30, 2, 14), ("Refresco cola 2 L", "Bebidas", "pieza", 42, 31, 6, 2, 4),
    ("Agua natural 1 L", "Bebidas", "pieza", 13, 7.5, 40, 2, 7), ("Jugo de mango 1 L", "Bebidas", "pieza", 28, 19, 12, 2, 1.2),
    ("Bebida energética", "Bebidas", "pieza", 32, 22, 18, 2, 1.5), ("Leche entera 1 L", "Lácteos", "pieza", 29, 23.5, 4, 1, 6),
    ("Queso fresco", "Lácteos", "kg", 160, 112, 3.2, 1, 1.4), ("Crema 200 ml", "Lácteos", "pieza", 22, 16, 9, 1, 2),
    ("Yogurt bebible", "Lácteos", "pieza", 14, 9.8, 15, 1, 3), ("Huevo", "Básicos", "kg", 52, 40, 9, 3, 2.6),
    ("Tortilla de harina paquete", "Básicos", "pieza", 38, 27, 10, 3, 2), ("Arroz 1 kg", "Básicos", "pieza", 32, 24, 14, 3, 1.4),
    ("Frijol negro 1 kg", "Básicos", "pieza", 38, 29, 11, 3, 1.3), ("Azúcar a granel", "Básicos", "kg", 30, 23, 18, 3, 1.8),
    ("Aceite 1 L", "Básicos", "pieza", 46, 36, 8, 3, 1.1), ("Pan de caja", "Panadería", "pieza", 52, 41, 5, 3, 1.6),
    ("Galletas surtidas", "Botanas", "pieza", 19, 13, 24, 3, 2.5), ("Papas fritas", "Botanas", "pieza", 18, 12.5, 30, 2, 5),
    ("Cacahuates japoneses", "Botanas", "pieza", 15, 9.5, 20, 3, 2), ("Chocolate barra", "Dulces", "pieza", 17, 11, 26, 3, 2.2),
    ("Chicles", "Dulces", "pieza", 2, 1.1, 200, 3, 9), ("Jabón de barra", "Limpieza", "pieza", 18, 12, 14, 3, 0.8),
    ("Detergente 1 kg", "Limpieza", "pieza", 44, 33, 7, 3, 0.7), ("Papel higiénico 4 rollos", "Limpieza", "pieza", 39, 30, 10, 3, 1.2),
    ("Cloro 1 L", "Limpieza", "pieza", 22, 14, 9, 3, 0.6), ("Veladora", "Hogar", "pieza", 25, 14, 16, 3, 0),
    ("Pila AA par", "Hogar", "pieza", 35, 22, 12, 3, 0), ("Encendedor", "Hogar", "pieza", 12, 6.5, 30, 3, 1.4),
    ("Café soluble 100 g", "Básicos", "pieza", 64, 52, 5, 3, 0.4), ("Atún en lata", "Básicos", "pieza", 26, 24.5, 20, 3, 1.3),
    ("Recarga celular $50", "Servicios", "servicio", 50, 47, 0, None, 2),
]
CLIENTES = [("Don Chema", "2875550101", 800), ("Señora Rosa", "2875550102", 600), ("Taller El Rayo", "2875550103", 2000),
            ("Maestra Lety", "2875550104", 500), ("Juanito de la esquina", "2875550105", 0)]
CURVA = {7: .3, 8: .8, 9: 1, 10: .9, 11: .8, 12: .9, 13: 1.2, 14: 1.3, 15: .9, 16: .8, 17: 1, 18: 1.4, 19: 1.6, 20: 1.3, 21: .7}


def main_demo():
    ruta = Path(os.environ["LIBRETA_DB"])
    for f in (ruta, Path(str(ruta) + "-wal"), Path(str(ruta) + "-shm")):
        if f.exists():
            f.unlink()
    c = TestClient(main.app)
    c.post("/api/registro", json={"negocio": "Abarrotes La Esquina (demo)", "giro": "Abarrotes", "nombre": "Doña Carmen",
                                  "correo": "demo@libreta.mx", "contrasena": "demostracion"}, headers=H).raise_for_status()
    c.patch("/api/negocio", json={"telefono": "287 000 0000", "direccion": "Calle Ficticia 17, Tuxtepec, Oax.",
                                  "datos_pago": "Transferencia a CLABE 000000000000000000 (ejemplo)", "dias_credito": 15}, headers=H)
    c.post("/api/usuarios", json={"nombre": "Beto", "correo": "caja@libreta.mx", "rol": "cajero", "contrasena": "cajero-demo"}, headers=H)
    provs = [c.post("/api/proveedores", json={"nombre": n, "contacto": k, "telefono": t, "dias_entrega": d}, headers=H).json()["id"]
             for n, k, t, d in PROVEEDORES]
    prods = []
    for i, (n, cat, u, pr, co, ex, pv, vel) in enumerate(PRODUCTOS):
        r = c.post("/api/productos", json={"nombre": n, "categoria": cat, "unidad": u, "precio": pr, "costo": co, "existencia": 0,
                                           "proveedor_id": provs[{1: 1, 2: 2, 3: 0}[pv] if cat != "Limpieza" else 3] if pv else None, "codigo": f"750{i:010d}",
                                           "favorito": vel >= 5}, headers=H).json()
        prods.append({"id": r["id"], "nombre": n, "unidad": u, "precio": pr * 100, "costo": co * 100, "exist": ex, "vel": vel})
    clientes = [c.post("/api/clientes", json={"nombre": n, "telefono": t, "limite_credito": l}, headers=H).json()["id"] for n, t, l in CLIENTES]

    # 6 semanas de historia, escritas directo para que sea rápido
    with bd().tx() as cx:
        nid = cx.execute("SELECT id FROM negocios").fetchone()[0]
        dueno = cx.execute("SELECT id FROM usuarios WHERE rol='dueno'").fetchone()[0]
        cajero = cx.execute("SELECT id FROM usuarios WHERE rol='cajero'").fetchone()[0]
        hoy = ahora().date()
        folio = 0
        for dias_atras in range(42, 0, -1):
            dia = hoy - dt.timedelta(days=dias_atras)
            tid = nuevo_id()
            cx.execute("INSERT INTO turnos (id, negocio_id, abrio, abierto, fondo, cerro, cerrado, esperado, contado, diferencia) "
                       "VALUES (?,?,?,?,?,?,?,0,0,0)", (tid, nid, cajero, f"{dia}T07:00:00", 50000, cajero, f"{dia}T21:30:00"))
            factor = 1.25 if dia.weekday() in (4, 5) else .7 if dia.weekday() == 6 else 1
            ef_turno = 0
            for prod in prods:
                vendidas = prod["vel"] * factor * random.uniform(.6, 1.4) if prod["vel"] else 0
                if prod["nombre"] in ("Veladora", "Pila AA par"):
                    vendidas = 0
                while vendidas > 0:
                    q = 1 if prod["unidad"] in ("pieza", "servicio") else round(random.choice([.25, .5, .75, 1]), 2)
                    if prod["unidad"] in ("pieza", "servicio") and vendidas < 1 and random.random() > vendidas:
                        break
                    vendidas -= q
                    h = random.choices(list(CURVA), weights=list(CURVA.values()))[0]
                    folio += 1
                    total = round(prod["precio"] * q)
                    fiado = total if random.random() < .04 else 0
                    cli = random.choice(clientes[:4]) if fiado else None
                    tarjeta = total if not fiado and random.random() < .12 else 0
                    ef = total - fiado - tarjeta
                    ef_turno += ef
                    vid = nuevo_id()
                    cx.execute("INSERT INTO ventas (id, negocio_id, folio, momento, turno_id, usuario_id, cliente_id, subtotal, total, costo, efectivo, "
                               "tarjeta, fiado) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                               (vid, nid, folio, f"{dia}T{h:02d}:{random.randint(0, 59):02d}:{random.randint(0, 59):02d}", tid, cajero, cli,
                                total, total, round(prod["costo"] * q), ef, tarjeta, fiado))
                    cx.execute("INSERT INTO venta_lineas (venta_id, producto_id, nombre, cantidad, precio, importe, costo) VALUES (?,?,?,?,?,?,?)",
                               (vid, prod["id"], prod["nombre"], q, prod["precio"], total, prod["costo"]))
            dif = random.choice([0, 0, 0, 0, -2000, 500]) if dias_atras > 2 else -15000 if dias_atras == 2 else 0
            cx.execute("UPDATE turnos SET esperado=?, contado=?, diferencia=? WHERE id=?", (50000 + ef_turno, 50000 + ef_turno + dif, dif, tid))
            if dia.day == 1 or dias_atras == 41:
                for cat, con, m in (("Renta", "Renta del local", 450000), ("Luz y agua", "CFE bimestral", 98000), ("Sueldos", "Sueldo de Beto", 380000)):
                    cx.execute("INSERT INTO gastos (id, negocio_id, momento, categoria, concepto, monto, metodo, usuario) VALUES (?,?,?,?,?,?, 'transferencia', 'Doña Carmen')",
                               (nuevo_id(), nid, f"{dia}T10:00:00", cat, con, m))
        for prod in prods:
            cx.execute("UPDATE productos SET existencia=?, creado=? WHERE id=?", (prod["exist"], f"{hoy - dt.timedelta(days=60)}T08:00:00", prod["id"]))
        # abonos de fiado
        for cl in clientes[:3]:
            cx.execute("INSERT INTO abonos (id, negocio_id, cliente_id, momento, monto, metodo, usuario) VALUES (?,?,?,?,?, 'efectivo', 'Beto')",
                       (nuevo_id(), nid, cl, f"{hoy - dt.timedelta(days=random.randint(3, 20))}T18:00:00", random.choice([10000, 20000, 15000])))
        # un fiado viejo de Don Chema para que se vea vencido
        folio += 1
        vid = nuevo_id()
        cx.execute("INSERT INTO ventas (id, negocio_id, folio, momento, usuario_id, cliente_id, subtotal, total, costo, fiado) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (vid, nid, folio, f"{hoy - dt.timedelta(days=38)}T19:10:00", cajero, clientes[0], 64000, 64000, 47000, 64000))
        cx.execute("INSERT INTO venta_lineas (venta_id, producto_id, nombre, cantidad, precio, importe, costo) VALUES (?,?,?,?,?,?,?)",
                   (vid, prods[13]["id"], prods[13]["nombre"], 2, 32000, 64000, 23500))

    # el día de hoy, por la API, como lo haría la caja
    cj = TestClient(main.app)
    cj.post("/api/sesion", json={"correo": "caja@libreta.mx", "contrasena": "cajero-demo"}, headers=H)
    cj.post("/api/turnos", json={"fondo": 500}, headers=H)
    for _ in range(22):
        sel = random.sample([p for p in prods if p["vel"] >= 1 and p["exist"] > 2], k=random.randint(1, 4))
        lineas = [{"producto_id": p["id"], "cantidad": 1 if p["unidad"] != "kg" else .5} for p in sel]
        tot = sum(p["precio"] * (1 if p["unidad"] != "kg" else .5) for p in sel) / 100
        r = cj.post("/api/ventas", json={"lineas": lineas, "pagos": {"efectivo": float(-(-tot // 50) * 50)}}, headers=H)
        if r.status_code != 200:
            print(r.text)
    v = cj.post("/api/ventas", json={"lineas": [{"producto_id": prods[0]["id"], "cantidad": 6}], "descuento": 24, "pagos": {"efectivo": 100},
                                     "autoriza": {"correo": "demo@libreta.mx", "contrasena": "demostracion"}}, headers=H).json()
    c.post(f"/api/ventas/{v['id']}/cancelar", json={"motivo": "Cliente se arrepintió, devolvió refrescos"}, headers=H)
    cj.post("/api/ventas", json={"lineas": [{"producto_id": prods[5]["id"], "cantidad": 2}, {"producto_id": prods[10]["id"], "cantidad": 1}],
                                 "cliente_id": clientes[1], "pagos": {"fiado": 96}}, headers=H)
    c.post(f"/api/productos/{prods[7]['id']}/ajuste", json={"tipo": "merma", "cantidad": 2, "motivo": "Caducó"}, headers=H)
    print("Demo lista en", ruta)


if __name__ == "__main__":
    main_demo()
