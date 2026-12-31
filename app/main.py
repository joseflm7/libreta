"""API de Libreta: punto de venta, inventario que se pide solo, fiado y corte de caja para cualquier negocio."""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import json
import math
import os
import re
import tempfile
from pathlib import Path

from fastapi import Cookie, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import pulso as P
from . import reportes
from . import seguridad as S
from .bitacora import anota, verifica as verifica_bitacora
from .db import bd, nuevo_id
from .tiempo import ZONA, ahora, ahora_utc, hoy

VERSION = "1.0.0"
MODO = os.environ.get("LIBRETA_MODO", "local")
WEB = Path(__file__).resolve().parent.parent / "web" / "dist"
COOKIE = "lbs"
DURACION_SESION = dt.timedelta(hours=14)
ROLES = ("dueno", "encargado", "cajero")
METODOS = ("efectivo", "tarjeta", "transferencia")
CATEGORIAS_GASTO = ["Renta", "Luz y agua", "Sueldos", "Proveedores sin factura", "Transporte", "Mantenimiento", "Publicidad",
                    "Impuestos", "Comisiones bancarias", "Otros"]


@contextlib.asynccontextmanager
async def ciclo(app: FastAPI):
    bd()
    yield


app = FastAPI(title="Libreta", version=VERSION, lifespan=ciclo,
              description="Administración para pymes: ventas, inventario, fiado, compras, gastos y corte de caja.")


@app.middleware("http")
async def protege(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith("/api/") \
            and request.headers.get("x-libreta") != "1":
        return JSONResponse({"detail": "Solicitud no permitida."}, status_code=403)
    r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
    return r


# ------------------------------------------------------------------ utilidades
def c(pesos: float | None) -> int:
    """Pesos a centavos."""
    return int(round((pesos or 0) * 100))


def p(centavos) -> float:
    return round((centavos or 0) / 100, 2)


def _uno(cx, sql: str, *a) -> dict | None:
    f = cx.execute(sql, a).fetchone()
    return dict(f) if f else None


def _momento() -> str:
    return ahora().replace(tzinfo=None).isoformat(timespec="seconds")


class FallaAcceso(HTTPException):
    confirmar = True


def _limita(cx, clave: str, maximo: int = 6, minutos: int = 10) -> None:
    desde = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutos)).isoformat()
    if cx.execute("SELECT COUNT(*) FROM intentos WHERE clave=? AND momento>=?", (clave, desde)).fetchone()[0] >= maximo:
        raise HTTPException(429, f"Demasiados intentos. Espera {minutos} minutos.")


def _sesion(cx, token: str | None) -> dict:
    if not token:
        raise HTTPException(401, "Inicia sesión.")
    s = _uno(cx, "SELECT * FROM sesiones WHERE token_hash=?", S.huella_token(token))
    if not s or s["expira"] < ahora_utc():
        raise HTTPException(401, "Tu sesión terminó. Vuelve a entrar.")
    u = _uno(cx, "SELECT id, negocio_id, correo, nombre, rol, activo FROM usuarios WHERE id=?", s["usuario_id"])
    if not u or not u["activo"]:
        raise HTTPException(401, "Usuario desactivado.")
    return u


def _rol(u: dict, *roles: str) -> None:
    if u["rol"] not in roles:
        raise HTTPException(403, "Tu usuario no tiene permiso para esto. Pídeselo al dueño.")


def _neg(cx, u) -> dict:
    return _uno(cx, "SELECT * FROM negocios WHERE id=?", u["negocio_id"])


def _turno(cx, nid: str) -> dict | None:
    return _uno(cx, "SELECT * FROM turnos WHERE negocio_id=? AND cerrado IS NULL", nid)


def _descarga(nombre: str, contenido: bytes, tipo: str) -> Response:
    seguro = re.sub(r"[^A-Za-z0-9 ._-]", "_", nombre)
    return Response(contenido, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{seguro}"'})


class Autoriza(BaseModel):
    correo: str
    contrasena: str


def _autoriza(cx, u: dict, aut: Autoriza | None, que: str) -> dict:
    """Dueño o encargado escribe su contraseña en la caja para autorizar algo. Devuelve quién autorizó."""
    if u["rol"] in ("dueno", "encargado"):
        return u
    if not aut:
        raise HTTPException(409, f"{que} necesita autorización del dueño o encargado.")
    clave = f"autoriza:{u['negocio_id']}"
    _limita(cx, clave, 5, 15)
    a = _uno(cx, "SELECT * FROM usuarios WHERE correo=? AND negocio_id=? AND activo=1 AND rol IN ('dueno','encargado')",
             aut.correo.strip().lower(), u["negocio_id"])
    if not a or not S.verifica_secreto(aut.contrasena, a["hash"]):
        cx.execute("INSERT INTO intentos (clave, momento) VALUES (?,?)", (clave, ahora_utc()))
        raise FallaAcceso(403, "La autorización no es válida.")
    return a


# ------------------------------------------------------------------ sesión y cuentas
class Registro(BaseModel):
    negocio: str = Field(min_length=2, max_length=120)
    giro: str = Field("", max_length=80)
    nombre: str = Field(min_length=2, max_length=120)
    correo: str = Field(min_length=5, max_length=160)
    contrasena: str = Field(min_length=8, max_length=200)


class Acceso(BaseModel):
    correo: str
    contrasena: str


@app.get("/api/salud")
def salud():
    return {"ok": True, "version": VERSION}


@app.get("/api/estado")
def estado():
    with bd().tx(escritura=False) as cx:
        n = cx.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
    return {"configurado": n > 0, "modo": MODO, "version": VERSION, "registro_abierto": MODO == "nube" or n == 0}


def _abre_sesion(response: Response, cx, uid: str) -> None:
    t = S.token()
    cx.execute("INSERT INTO sesiones (token_hash, usuario_id, expira) VALUES (?,?,?)",
               (S.huella_token(t), uid, (dt.datetime.now(dt.timezone.utc) + DURACION_SESION).isoformat()))
    response.set_cookie(COOKIE, t, httponly=True, samesite="strict", secure=MODO == "nube",
                        max_age=int(DURACION_SESION.total_seconds()))


@app.post("/api/registro")
def registro(d: Registro, response: Response):
    correo = d.correo.strip().lower()
    with bd().tx() as cx:
        if MODO != "nube" and cx.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]:
            raise HTTPException(403, "Este equipo ya tiene un negocio. Pide al dueño que te dé acceso.")
        if _uno(cx, "SELECT id FROM usuarios WHERE correo=?", correo):
            raise HTTPException(409, "Ya existe una cuenta con ese correo.")
        nid, uid = nuevo_id(), nuevo_id()
        cx.execute("INSERT INTO negocios (id, nombre, giro, creado) VALUES (?,?,?,?)", (nid, d.negocio.strip(), d.giro.strip(), ahora_utc()))
        cx.execute("INSERT INTO usuarios (id, negocio_id, correo, nombre, rol, hash, creado) VALUES (?,?,?,?, 'dueno', ?, ?)",
                   (uid, nid, correo, d.nombre.strip(), S.hash_secreto(d.contrasena), ahora_utc()))
        anota(cx, nid, correo, "crea_negocio")
        _abre_sesion(response, cx, uid)
    return {"ok": True}


@app.post("/api/sesion")
def entra(d: Acceso, response: Response):
    correo = d.correo.strip().lower()
    with bd().tx() as cx:
        clave = f"acceso:{correo}"
        _limita(cx, clave)
        u = _uno(cx, "SELECT * FROM usuarios WHERE correo=? AND activo=1", correo)
        if not u or not S.verifica_secreto(d.contrasena, u["hash"]):
            cx.execute("INSERT INTO intentos (clave, momento) VALUES (?,?)", (clave, ahora_utc()))
            raise FallaAcceso(401, "Correo o contraseña incorrectos.")
        cx.execute("DELETE FROM sesiones WHERE expira<?", (ahora_utc(),))
        _abre_sesion(response, cx, u["id"])
    return {"ok": True, "rol": u["rol"]}


@app.delete("/api/sesion")
def sale(response: Response, lbs: str | None = Cookie(None)):
    if lbs:
        with bd().tx() as cx:
            cx.execute("DELETE FROM sesiones WHERE token_hash=?", (S.huella_token(lbs),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


def _negocio_publico(n: dict) -> dict:
    n = dict(n)
    n["descuento_libre"] = n["descuento_libre"]
    return n


@app.get("/api/yo")
def yo(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        t = _turno(cx, u["negocio_id"])
        return {**u, "negocio": _negocio_publico(_neg(cx, u)), "turno": t, "modo": MODO, "version": VERSION}


class NuevoUsuario(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    correo: str = Field(min_length=5, max_length=160)
    rol: str = Field(pattern="^(encargado|cajero)$")
    contrasena: str = Field(min_length=8, max_length=200)


@app.get("/api/usuarios")
def usuarios(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return [dict(r) for r in cx.execute("SELECT id, nombre, correo, rol, activo, creado FROM usuarios WHERE negocio_id=? ORDER BY rol, nombre",
                                             (u["negocio_id"],))]


@app.post("/api/usuarios")
def crea_usuario(d: NuevoUsuario, lbs: str | None = Cookie(None)):
    correo = d.correo.strip().lower()
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno")
        if _uno(cx, "SELECT id FROM usuarios WHERE correo=?", correo):
            raise HTTPException(409, "Ya existe un usuario con ese correo.")
        cx.execute("INSERT INTO usuarios (id, negocio_id, correo, nombre, rol, hash, creado) VALUES (?,?,?,?,?,?,?)",
                   (nuevo_id(), u["negocio_id"], correo, d.nombre.strip(), d.rol, S.hash_secreto(d.contrasena), ahora_utc()))
        anota(cx, u["negocio_id"], u["correo"], "crea_usuario", correo=correo, rol=d.rol)
    return {"ok": True}


@app.post("/api/usuarios/{uid}/desactivar")
def desactiva(uid: str, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno")
        if uid == u["id"]:
            raise HTTPException(400, "No puedes quitarte el acceso a ti mismo.")
        cx.execute("UPDATE usuarios SET activo=0 WHERE id=? AND negocio_id=?", (uid, u["negocio_id"]))
        cx.execute("DELETE FROM sesiones WHERE usuario_id=?", (uid,))
        anota(cx, u["negocio_id"], u["correo"], "desactiva_usuario", usuario_id=uid)
    return {"ok": True}


class CambiosNegocio(BaseModel):
    nombre: str | None = Field(None, min_length=2, max_length=120)
    giro: str | None = None
    telefono: str | None = None
    direccion: str | None = None
    rfc: str | None = None
    mensaje_ticket: str | None = Field(None, max_length=200)
    datos_pago: str | None = Field(None, max_length=300)
    descuento_libre: float | None = Field(None, ge=0, le=100)
    dias_credito: int | None = Field(None, ge=1, le=120)


@app.patch("/api/negocio")
def cambia_negocio(d: CambiosNegocio, lbs: str | None = Cookie(None)):
    cambios = d.model_dump(exclude_none=True)
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno")
        if cambios:
            cx.execute(f"UPDATE negocios SET {', '.join(k + '=?' for k in cambios)} WHERE id=?", (*cambios.values(), u["negocio_id"]))
            anota(cx, u["negocio_id"], u["correo"], "cambia_negocio", campos=sorted(cambios))
    return {"ok": True}


# ------------------------------------------------------------------ productos e inventario
class DatosProducto(BaseModel):
    nombre: str = Field(min_length=1, max_length=160)
    codigo: str = Field("", max_length=60)
    categoria: str = Field("General", max_length=60)
    unidad: str = Field("pieza", pattern="^(pieza|kg|litro|metro|servicio)$")
    precio: float = Field(ge=0, le=10_000_000)
    costo: float = Field(0, ge=0, le=10_000_000)
    existencia: float = Field(0, ge=-1_000_000, le=10_000_000)
    minimo: float = Field(0, ge=0)
    proveedor_id: str | None = None
    controla_inventario: bool = True
    favorito: bool = False


class CambiosProducto(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=160)
    codigo: str | None = None
    categoria: str | None = None
    unidad: str | None = Field(None, pattern="^(pieza|kg|litro|metro|servicio)$")
    precio: float | None = Field(None, ge=0)
    minimo: float | None = Field(None, ge=0)
    proveedor_id: str | None = None
    controla_inventario: bool | None = None
    favorito: bool | None = None
    activo: bool | None = None


def _prod_publico(pr: dict, ve_costos: bool) -> dict:
    pr = dict(pr)
    pr["precio"] = p(pr["precio"])
    pr["costo"] = p(pr["costo"]) if ve_costos else None
    for k in ("dinero",):
        if k in pr:
            pr[k] = p(pr[k]) if ve_costos else None
    if not ve_costos:
        pr.pop("margen", None)
    return pr


def _mueve(cx, nid, pid, tipo, cantidad, costo, referencia, usuario, motivo="") -> float:
    pr = _uno(cx, "SELECT existencia, controla_inventario FROM productos WHERE id=?", pid)
    if not pr or not pr["controla_inventario"]:
        return pr["existencia"] if pr else 0
    nueva = round(pr["existencia"] + cantidad, 3)
    cx.execute("UPDATE productos SET existencia=? WHERE id=?", (nueva, pid))
    cx.execute("INSERT INTO movimientos (negocio_id, producto_id, momento, tipo, cantidad, existencia, costo, referencia, motivo, usuario) "
               "VALUES (?,?,?,?,?,?,?,?,?,?)", (nid, pid, _momento(), tipo, cantidad, nueva, costo, referencia, motivo, usuario))
    return nueva


@app.get("/api/productos")
def productos(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        ve = u["rol"] != "cajero"
        inv = P.inventario(cx, u["negocio_id"], hoy())
        provs = {r["id"]: r["nombre"] for r in cx.execute("SELECT id, nombre FROM proveedores WHERE negocio_id=?", (u["negocio_id"],))}
        for x in inv:
            x["proveedor"] = provs.get(x["proveedor_id"], "")
        return sorted([_prod_publico(x, ve) for x in inv], key=lambda x: (x["categoria"], x["nombre"]))


@app.get("/api/productos/buscar")
def busca_productos(q: str = "", lbs: str | None = Cookie(None)):
    q = q.strip()
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        if q:
            exacto = cx.execute("SELECT * FROM productos WHERE negocio_id=? AND activo=1 AND codigo=? LIMIT 1", (u["negocio_id"], q)).fetchall()
            filas = exacto or cx.execute(
                "SELECT * FROM productos WHERE negocio_id=? AND activo=1 AND (nombre LIKE ? OR codigo LIKE ? OR categoria LIKE ?) "
                "ORDER BY favorito DESC, nombre LIMIT 30", (u["negocio_id"], f"%{q}%", f"{q}%", f"{q}%")).fetchall()
        else:
            filas = cx.execute("SELECT p.* FROM productos p LEFT JOIN (SELECT l.producto_id, COUNT(*) n FROM venta_lineas l "
                               "JOIN ventas v ON v.id=l.venta_id WHERE v.negocio_id=? AND v.momento>=? GROUP BY l.producto_id) x "
                               "ON x.producto_id=p.id WHERE p.negocio_id=? AND p.activo=1 ORDER BY p.favorito DESC, COALESCE(x.n,0) DESC, p.nombre LIMIT 24",
                               (u["negocio_id"], (hoy() - dt.timedelta(days=30)).isoformat(), u["negocio_id"])).fetchall()
        return [{"id": r["id"], "nombre": r["nombre"], "codigo": r["codigo"], "precio": p(r["precio"]), "unidad": r["unidad"],
                 "existencia": r["existencia"], "controla_inventario": bool(r["controla_inventario"]), "categoria": r["categoria"],
                 "favorito": bool(r["favorito"])} for r in filas]


@app.post("/api/productos")
def crea_producto(d: DatosProducto, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        if d.codigo and _uno(cx, "SELECT id FROM productos WHERE negocio_id=? AND codigo=? AND activo=1", u["negocio_id"], d.codigo.strip()):
            raise HTTPException(409, "Ya hay un producto con ese código.")
        pid = nuevo_id()
        cx.execute("INSERT INTO productos (id, negocio_id, nombre, codigo, categoria, unidad, precio, costo, existencia, minimo, proveedor_id, "
                   "controla_inventario, favorito, creado) VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,?)",
                   (pid, u["negocio_id"], d.nombre.strip(), d.codigo.strip(), d.categoria.strip() or "General", d.unidad, c(d.precio),
                    d.costo * 100, d.minimo, d.proveedor_id or None, int(d.controla_inventario and d.unidad != "servicio"),
                    int(d.favorito), _momento()))
        if d.existencia:
            _mueve(cx, u["negocio_id"], pid, "alta", d.existencia, d.costo * 100, "inventario inicial", u["nombre"])
        anota(cx, u["negocio_id"], u["correo"], "crea_producto", nombre=d.nombre, precio=d.precio)
    return {"id": pid}


@app.patch("/api/productos/{pid}")
def cambia_producto(pid: str, d: CambiosProducto, lbs: str | None = Cookie(None)):
    cambios = d.model_dump(exclude_none=True)
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        pr = _uno(cx, "SELECT * FROM productos WHERE id=? AND negocio_id=?", pid, u["negocio_id"])
        if not pr:
            raise HTTPException(404, "No existe ese producto.")
        if "precio" in cambios:
            cambios["precio"] = c(cambios["precio"])
        for k in ("controla_inventario", "favorito", "activo"):
            if k in cambios:
                cambios[k] = int(cambios[k])
        if "proveedor_id" in cambios and not cambios["proveedor_id"]:
            cambios["proveedor_id"] = None
        if cambios:
            cx.execute(f"UPDATE productos SET {', '.join(k + '=?' for k in cambios)} WHERE id=?", (*cambios.values(), pid))
            if "precio" in cambios and cambios["precio"] != pr["precio"]:
                anota(cx, u["negocio_id"], u["correo"], "cambia_precio", producto=pr["nombre"], antes=p(pr["precio"]), despues=p(cambios["precio"]))
    return {"ok": True}


class Ajuste(BaseModel):
    tipo: str = Field(pattern="^(conteo|merma|entrada)$")
    cantidad: float = Field(ge=0, le=10_000_000)
    motivo: str = Field("", max_length=200)


@app.post("/api/productos/{pid}/ajuste")
def ajusta(pid: str, d: Ajuste, lbs: str | None = Cookie(None)):
    """conteo: la cantidad es lo que hay físicamente; merma: lo que se perdió; entrada: lo que llegó sin compra registrada."""
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        pr = _uno(cx, "SELECT * FROM productos WHERE id=? AND negocio_id=?", pid, u["negocio_id"])
        if not pr:
            raise HTTPException(404, "No existe ese producto.")
        if d.tipo == "merma" and not d.motivo.strip():
            raise HTTPException(422, "Escribe el motivo de la merma (caducó, se rompió, consumo interno…).")
        delta = d.cantidad - pr["existencia"] if d.tipo == "conteo" else -d.cantidad if d.tipo == "merma" else d.cantidad
        if delta == 0:
            return {"existencia": pr["existencia"], "diferencia": 0}
        tipo = "ajuste" if d.tipo == "conteo" else d.tipo
        nueva = _mueve(cx, u["negocio_id"], pid, tipo, delta, pr["costo"], "conteo físico" if d.tipo == "conteo" else "", u["nombre"], d.motivo)
        anota(cx, u["negocio_id"], u["correo"], f"inventario_{d.tipo}", producto=pr["nombre"], cantidad=delta,
              valor=p(delta * pr["costo"]), motivo=d.motivo)
    return {"existencia": nueva, "diferencia": delta, "valor": p(delta * pr["costo"])}


@app.get("/api/productos/{pid}/movimientos")
def movimientos(pid: str, lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return [{**dict(r), "costo": p(r["costo"])} for r in cx.execute(
            "SELECT * FROM movimientos WHERE producto_id=? AND negocio_id=? ORDER BY id DESC LIMIT 100", (pid, u["negocio_id"]))]


@app.post("/api/productos/importar")
async def importa_productos(archivo: UploadFile = File(...), lbs: str | None = Cookie(None)):
    """CSV con columnas: nombre, precio y opcionales codigo, costo, existencia, minimo, categoria, unidad."""
    datos = await archivo.read(5 * 1024 * 1024 + 1)
    if len(datos) > 5 * 1024 * 1024:
        raise HTTPException(413, "El archivo es demasiado grande.")
    texto = None
    for enc in ("utf-8-sig", "latin-1"):
        try:
            texto = datos.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sep = ";" if texto.count(";") > texto.count(",") else ","
    lector = csv.DictReader(io.StringIO(texto), delimiter=sep)
    norm = lambda s: re.sub(r"[^a-z]", "", (s or "").lower().replace("ó", "o").replace("í", "i").replace("á", "a"))
    nuevos = actualizados = 0
    errores = []
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        for i, fila in enumerate(lector, 2):
            f = {norm(k): (v or "").strip() for k, v in fila.items() if k}
            nombre = f.get("nombre") or f.get("producto") or f.get("descripcion")
            try:
                precio = float((f.get("precio") or f.get("precioventa") or "").replace("$", "").replace(",", ""))
            except ValueError:
                errores.append(f"Renglón {i}: falta el precio.")
                continue
            if not nombre:
                errores.append(f"Renglón {i}: falta el nombre.")
                continue
            num = lambda k: float((f.get(k) or "0").replace("$", "").replace(",", "") or 0)
            try:
                costo, exist, minimo = num("costo"), num("existencia") or num("stock") or num("cantidad"), num("minimo")
            except ValueError:
                errores.append(f"Renglón {i}: un número no se entiende.")
                continue
            unidad = f.get("unidad", "pieza").lower()
            unidad = {"pz": "pieza", "pza": "pieza", "piezas": "pieza", "kilo": "kg", "kilos": "kg", "lt": "litro", "l": "litro",
                      "litros": "litro", "m": "metro"}.get(unidad, unidad)
            if unidad not in ("pieza", "kg", "litro", "metro", "servicio"):
                unidad = "pieza"
            codigo = f.get("codigo") or f.get("codigodebarras") or f.get("sku") or ""
            previo = _uno(cx, "SELECT id FROM productos WHERE negocio_id=? AND activo=1 AND ((codigo=? AND codigo!='') OR nombre=?)",
                          u["negocio_id"], codigo, nombre)
            if previo:
                cx.execute("UPDATE productos SET precio=?, costo=CASE WHEN ?>0 THEN ? ELSE costo END, minimo=?, categoria=? WHERE id=?",
                           (c(precio), costo, costo * 100, minimo, f.get("categoria") or "General", previo["id"]))
                actualizados += 1
            else:
                pid = nuevo_id()
                cx.execute("INSERT INTO productos (id, negocio_id, nombre, codigo, categoria, unidad, precio, costo, existencia, minimo, "
                           "controla_inventario, creado) VALUES (?,?,?,?,?,?,?,?,0,?,?,?)",
                           (pid, u["negocio_id"], nombre, codigo, f.get("categoria") or "General", unidad, c(precio), costo * 100, minimo,
                            int(unidad != "servicio"), _momento()))
                if exist:
                    _mueve(cx, u["negocio_id"], pid, "alta", exist, costo * 100, "importación", u["nombre"])
                nuevos += 1
        anota(cx, u["negocio_id"], u["correo"], "importa_productos", nuevos=nuevos, actualizados=actualizados)
    return {"nuevos": nuevos, "actualizados": actualizados, "errores": errores[:30]}


# ------------------------------------------------------------------ caja (turnos)
class AbreTurno(BaseModel):
    fondo: float = Field(ge=0, le=1_000_000)


@app.post("/api/turnos")
def abre_turno(d: AbreTurno, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        if _turno(cx, u["negocio_id"]):
            raise HTTPException(409, "Ya hay una caja abierta.")
        tid = nuevo_id()
        cx.execute("INSERT INTO turnos (id, negocio_id, abrio, abierto, fondo) VALUES (?,?,?,?,?)",
                   (tid, u["negocio_id"], u["id"], _momento(), c(d.fondo)))
        anota(cx, u["negocio_id"], u["correo"], "abre_caja", fondo=d.fondo)
    return {"id": tid}


def _esperado(cx, t: dict) -> dict:
    v = cx.execute("SELECT COALESCE(SUM(efectivo - cambio),0) ef, COALESCE(SUM(tarjeta),0) tj, COALESCE(SUM(transferencia),0) tr, "
                   "COALESCE(SUM(fiado),0) fi, COUNT(*) n FROM ventas WHERE turno_id=? AND estado='vigente'", (t["id"],)).fetchone()
    ab = cx.execute("SELECT COALESCE(SUM(CASE WHEN metodo='efectivo' THEN monto END),0) ef, COALESCE(SUM(monto),0) tot FROM abonos WHERE turno_id=?",
                    (t["id"],)).fetchone()
    ga = cx.execute("SELECT COALESCE(SUM(monto),0) FROM gastos WHERE turno_id=? AND metodo='efectivo'", (t["id"],)).fetchone()[0]
    canc = cx.execute("SELECT COUNT(*), COALESCE(SUM(total),0) FROM ventas WHERE turno_id=? AND estado='cancelada'", (t["id"],)).fetchone()
    esperado = t["fondo"] + v["ef"] + ab["ef"] - ga
    return {"fondo": t["fondo"], "ventas_efectivo": v["ef"], "tarjeta": v["tj"], "transferencia": v["tr"], "fiado": v["fi"],
            "tickets": v["n"], "abonos_efectivo": ab["ef"], "abonos": ab["tot"], "gastos_efectivo": ga, "esperado": esperado,
            "canceladas": canc[0], "canceladas_total": canc[1]}


def _turno_publico(cx, t: dict, u: dict) -> dict:
    """Un cajero no ve cuánto debe haber en caja hasta que cuenta: el corte es a ciegas."""
    r = dict(t)
    r["abrio_nombre"] = cx.execute("SELECT nombre FROM usuarios WHERE id=?", (t["abrio"],)).fetchone()[0]
    r["desglose"] = json.loads(t["desglose"] or "{}")
    resumen = _esperado(cx, t)
    ciego = u["rol"] == "cajero" and not t["cerrado"]
    r["resumen"] = {k: (None if ciego and k in ("esperado", "ventas_efectivo", "abonos_efectivo") else p(v)) if k not in ("tickets", "canceladas") else v
                    for k, v in resumen.items()}
    for k in ("fondo", "esperado", "contado", "diferencia"):
        if r.get(k) is not None:
            r[k] = p(r[k])
    if ciego:
        r["esperado"] = None
    return r


@app.get("/api/turnos/actual")
def turno_actual(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        t = _turno(cx, u["negocio_id"])
        return _turno_publico(cx, t, u) if t else None


DENOMINACIONES = {"1000": 100000, "500": 50000, "200": 20000, "100": 10000, "50": 5000, "20": 2000, "10": 1000, "5": 500,
                  "2": 200, "1": 100, "0.5": 50}


class CierraTurno(BaseModel):
    desglose: dict[str, float] = {}
    contado: float | None = Field(None, ge=0)
    nota: str = Field("", max_length=300)


@app.post("/api/turnos/cerrar")
def cierra_turno(d: CierraTurno, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        t = _turno(cx, u["negocio_id"])
        if not t:
            raise HTTPException(409, "No hay caja abierta.")
        if d.desglose:
            contado = sum(DENOMINACIONES[k] * max(int(v), 0) for k, v in d.desglose.items() if k in DENOMINACIONES)
            contado += c(d.desglose.get("monedas_sueltas", 0))
        elif d.contado is not None:
            contado = c(d.contado)
        else:
            raise HTTPException(422, "Cuenta el efectivo de la caja.")
        res = _esperado(cx, t)
        dif = contado - res["esperado"]
        cx.execute("UPDATE turnos SET cerro=?, cerrado=?, esperado=?, contado=?, diferencia=?, desglose=?, nota=? WHERE id=?",
                   (u["id"], _momento(), res["esperado"], contado, dif, json.dumps(d.desglose), d.nota, t["id"]))
        anota(cx, u["negocio_id"], u["correo"], "corte_caja", esperado=p(res["esperado"]), contado=p(contado), diferencia=p(dif))
        t = _uno(cx, "SELECT * FROM turnos WHERE id=?", t["id"])
        r = _turno_publico(cx, t, {**u, "rol": "dueno"})
    return r


@app.get("/api/turnos")
def lista_turnos(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        nombres = {r["id"]: r["nombre"] for r in cx.execute("SELECT id, nombre FROM usuarios WHERE negocio_id=?", (u["negocio_id"],))}
        salida = []
        for t in cx.execute("SELECT * FROM turnos WHERE negocio_id=? ORDER BY abierto DESC LIMIT 60", (u["negocio_id"],)):
            r = _turno_publico(cx, dict(t), u)
            r["cerro_nombre"] = nombres.get(t["cerro"], "")
            salida.append(r)
        return salida


# ------------------------------------------------------------------ ventas
class Linea(BaseModel):
    producto_id: str | None = None
    nombre: str | None = Field(None, max_length=160)
    cantidad: float = Field(gt=0, le=100_000)
    precio: float | None = Field(None, ge=0)
    descuento: float = Field(0, ge=0)            # pesos de descuento en la línea


class Pagos(BaseModel):
    efectivo: float = Field(0, ge=0)
    tarjeta: float = Field(0, ge=0)
    transferencia: float = Field(0, ge=0)
    fiado: float = Field(0, ge=0)


class NuevaVenta(BaseModel):
    lineas: list[Linea] = Field(min_length=1, max_length=300)
    descuento: float = Field(0, ge=0)
    cliente_id: str | None = None
    pagos: Pagos
    autoriza: Autoriza | None = None


@app.post("/api/ventas")
def vende(d: NuevaVenta, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        neg = _neg(cx, u)
        t = _turno(cx, u["negocio_id"])
        if not t:
            raise HTTPException(409, "Abre la caja antes de vender.")
        lineas, subtotal, desc_lineas, costo_total, cambios_precio = [], 0, 0, 0.0, []
        for ln in d.lineas:
            if ln.producto_id:
                pr = _uno(cx, "SELECT * FROM productos WHERE id=? AND negocio_id=? AND activo=1", ln.producto_id, u["negocio_id"])
                if not pr:
                    raise HTTPException(404, "Un producto del ticket ya no existe.")
                precio = pr["precio"]
                if ln.precio is not None and c(ln.precio) != pr["precio"]:
                    cambios_precio.append(pr["nombre"])
                    precio = c(ln.precio)
                nombre, costo = pr["nombre"], pr["costo"]
            else:
                if not ln.nombre or ln.precio is None:
                    raise HTTPException(422, "Una venta libre necesita descripción y precio.")
                pr, precio, nombre, costo = None, c(ln.precio), ln.nombre.strip(), 0
            if pr and pr["unidad"] == "pieza" and abs(ln.cantidad - round(ln.cantidad)) > 1e-9:
                raise HTTPException(422, f"{nombre} se vende por pieza: la cantidad debe ser entera.")
            importe_bruto = round(precio * ln.cantidad)
            desc = min(c(ln.descuento), importe_bruto)
            lineas.append((pr, nombre, ln.cantidad, precio, desc, importe_bruto - desc, costo))
            subtotal += importe_bruto
            desc_lineas += desc
            costo_total += costo * ln.cantidad
        descuento = desc_lineas + min(c(d.descuento), subtotal - desc_lineas)
        total = subtotal - descuento
        autorizo = None
        pct = descuento / subtotal * 100 if subtotal else 0
        if pct > neg["descuento_libre"] + 1e-9 or cambios_precio:
            que = f"Un descuento de {pct:.0f} %" if pct > neg["descuento_libre"] else f"Cambiar el precio de {', '.join(cambios_precio)}"
            autorizo = _autoriza(cx, u, d.autoriza, que)["nombre"]
        pg = d.pagos
        ef, tj, tr, fi = c(pg.efectivo), c(pg.tarjeta), c(pg.transferencia), c(pg.fiado)
        no_efectivo = tj + tr + fi
        if no_efectivo > total:
            raise HTTPException(422, "Lo pagado con tarjeta, transferencia o fiado supera el total.")
        if ef + no_efectivo < total:
            raise HTTPException(422, f"Faltan ${p(total - ef - no_efectivo):,.2f} por cobrar.")
        cambio = ef + no_efectivo - total
        cliente = None
        if d.cliente_id:
            cliente = _uno(cx, "SELECT * FROM clientes WHERE id=? AND negocio_id=? AND activo=1", d.cliente_id, u["negocio_id"])
            if not cliente:
                raise HTTPException(404, "No existe ese cliente.")
        if fi:
            if not cliente:
                raise HTTPException(422, "Para fiar elige al cliente.")
            saldo = next((s["saldo"] for s in P.saldos_clientes(cx, u["negocio_id"], hoy(), neg["dias_credito"]) if s["id"] == cliente["id"]), 0)
            if not cliente["limite_credito"]:
                autorizo = autorizo or _autoriza(cx, u, d.autoriza, f"Fiarle a {cliente['nombre']} (no tiene crédito autorizado)")["nombre"]
            elif saldo + fi > cliente["limite_credito"]:
                autorizo = autorizo or _autoriza(cx, u, d.autoriza, f"Pasar el límite de crédito de {cliente['nombre']}")["nombre"]
        folio = cx.execute("SELECT COALESCE(MAX(folio),0)+1 FROM ventas WHERE negocio_id=?", (u["negocio_id"],)).fetchone()[0]
        vid = nuevo_id()
        cx.execute("INSERT INTO ventas (id, negocio_id, folio, momento, turno_id, usuario_id, cliente_id, subtotal, descuento, total, costo, "
                   "efectivo, tarjeta, transferencia, fiado, cambio, autorizo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (vid, u["negocio_id"], folio, _momento(), t["id"], u["id"], d.cliente_id, subtotal, descuento, total, round(costo_total),
                    ef, tj, tr, fi, cambio, autorizo))
        sin_stock = []
        for pr, nombre, cant, precio, desc, importe, costo in lineas:
            cx.execute("INSERT INTO venta_lineas (venta_id, producto_id, nombre, cantidad, precio, descuento, importe, costo) VALUES (?,?,?,?,?,?,?,?)",
                       (vid, pr["id"] if pr else None, nombre, cant, precio, desc, importe, costo))
            if pr:
                nueva = _mueve(cx, u["negocio_id"], pr["id"], "venta", -cant, costo, f"venta {folio}", u["nombre"])
                if pr["controla_inventario"] and nueva < 0:
                    sin_stock.append(nombre)
        if autorizo and u["rol"] != "cajero":
            cx.execute("UPDATE ventas SET autorizo=NULL WHERE id=?", (vid,))
            autorizo = None
        if autorizo and u["rol"] == "cajero":
            anota(cx, u["negocio_id"], u["correo"], "venta_autorizada", folio=folio, autorizo=autorizo, descuento=p(descuento),
                  precios=cambios_precio, fiado=p(fi))
    return {"id": vid, "folio": folio, "total": p(total), "cambio": p(cambio), "sin_existencia": sin_stock}


def _venta(cx, nid: str, vid: str) -> dict:
    v = _uno(cx, "SELECT v.*, u.nombre cajero, cl.nombre cliente, cl.telefono cliente_telefono FROM ventas v JOIN usuarios u ON u.id=v.usuario_id "
                 "LEFT JOIN clientes cl ON cl.id=v.cliente_id WHERE v.id=? AND v.negocio_id=?", vid, nid)
    if not v:
        raise HTTPException(404, "No existe esa venta.")
    v["lineas"] = [{**dict(r), "precio": p(r["precio"]), "descuento": p(r["descuento"]), "importe": p(r["importe"])}
                   for r in cx.execute("SELECT nombre, cantidad, precio, descuento, importe FROM venta_lineas WHERE venta_id=?", (vid,))]
    for k in ("subtotal", "descuento", "total", "efectivo", "tarjeta", "transferencia", "fiado", "cambio"):
        v[k] = p(v[k])
    v.pop("costo", None)
    return v


@app.get("/api/ventas")
def lista_ventas(fecha: str | None = None, lbs: str | None = Cookie(None)):
    f = fecha or hoy().isoformat()
    try:
        d0 = dt.date.fromisoformat(f)
    except ValueError:
        raise HTTPException(422, "Fecha no válida.")
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        cond, par = "v.negocio_id=? AND v.momento>=? AND v.momento<?", [u["negocio_id"], d0.isoformat(), (d0 + dt.timedelta(days=1)).isoformat()]
        if u["rol"] == "cajero":
            cond += " AND v.usuario_id=?"
            par.append(u["id"])
        filas = cx.execute(f"SELECT v.id, v.folio, v.momento, v.total, v.efectivo, v.tarjeta, v.transferencia, v.fiado, v.estado, v.motivo, "
                           f"v.autorizo, v.descuento, u.nombre cajero, cl.nombre cliente FROM ventas v JOIN usuarios u ON u.id=v.usuario_id "
                           f"LEFT JOIN clientes cl ON cl.id=v.cliente_id WHERE {cond} ORDER BY v.momento DESC", par).fetchall()
        return [{**dict(r), **{k: p(r[k]) for k in ("total", "efectivo", "tarjeta", "transferencia", "fiado", "descuento")}} for r in filas]


@app.get("/api/ventas/{vid}")
def ver_venta(vid: str, lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        v = _venta(cx, u["negocio_id"], vid)
        n = _neg(cx, u)
        v["negocio"] = {k: n[k] for k in ("nombre", "telefono", "direccion", "rfc", "mensaje_ticket")}
        return v


class Cancela(BaseModel):
    motivo: str = Field(min_length=4, max_length=200)
    autoriza: Autoriza | None = None


@app.post("/api/ventas/{vid}/cancelar")
def cancela_venta(vid: str, d: Cancela, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        v = _uno(cx, "SELECT * FROM ventas WHERE id=? AND negocio_id=?", vid, u["negocio_id"])
        if not v:
            raise HTTPException(404, "No existe esa venta.")
        if v["estado"] == "cancelada":
            raise HTTPException(409, "Esa venta ya estaba cancelada.")
        autor = _autoriza(cx, u, d.autoriza, "Cancelar una venta")
        quien = autor["nombre"]
        cx.execute("UPDATE ventas SET estado='cancelada', cancelada=?, cancelo=?, motivo=? WHERE id=?",
                   (_momento(), autor["id"], d.motivo.strip(), vid))
        for ln in cx.execute("SELECT * FROM venta_lineas WHERE venta_id=? AND producto_id IS NOT NULL", (vid,)).fetchall():
            _mueve(cx, u["negocio_id"], ln["producto_id"], "cancelacion", ln["cantidad"], ln["costo"], f"cancelación venta {v['folio']}", u["nombre"])
        anota(cx, u["negocio_id"], u["correo"], "cancela_venta", folio=v["folio"], total=p(v["total"]), motivo=d.motivo, autorizo=quien)
    return {"ok": True}


# ------------------------------------------------------------------ clientes y fiado
class DatosCliente(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    telefono: str = Field("", max_length=20)
    limite_credito: float = Field(0, ge=0, le=10_000_000)
    notas: str = Field("", max_length=500)


class CambiosCliente(BaseModel):
    nombre: str | None = Field(None, min_length=2, max_length=120)
    telefono: str | None = None
    limite_credito: float | None = Field(None, ge=0)
    notas: str | None = None
    activo: bool | None = None


def _cliente_publico(s: dict, ve_token: bool = True) -> dict:
    s = dict(s)
    for k in ("saldo", "limite_credito", "disponible"):
        if s.get(k) is not None:
            s[k] = p(s[k])
    if not ve_token:
        s.pop("token", None)
    return s


@app.get("/api/clientes")
def clientes(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        n = _neg(cx, u)
        return [_cliente_publico(s) for s in P.saldos_clientes(cx, u["negocio_id"], hoy(), n["dias_credito"])]


@app.post("/api/clientes")
def crea_cliente(d: DatosCliente, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        if d.limite_credito and u["rol"] == "cajero":
            raise HTTPException(403, "Solo el dueño o el encargado dan crédito. Registra al cliente sin límite.")
        cid = nuevo_id()
        cx.execute("INSERT INTO clientes (id, negocio_id, nombre, telefono, limite_credito, notas, token, creado) VALUES (?,?,?,?,?,?,?,?)",
                   (cid, u["negocio_id"], d.nombre.strip(), re.sub(r"\D", "", d.telefono), c(d.limite_credito), d.notas, S.token(), _momento()))
        anota(cx, u["negocio_id"], u["correo"], "crea_cliente", nombre=d.nombre, limite=d.limite_credito)
    return {"id": cid}


@app.patch("/api/clientes/{cid}")
def cambia_cliente(cid: str, d: CambiosCliente, lbs: str | None = Cookie(None)):
    cambios = d.model_dump(exclude_none=True)
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        if "limite_credito" in cambios:
            _rol(u, "dueno", "encargado")
            cambios["limite_credito"] = c(cambios["limite_credito"])
        if "telefono" in cambios:
            cambios["telefono"] = re.sub(r"\D", "", cambios["telefono"])
        if "activo" in cambios:
            cambios["activo"] = int(cambios["activo"])
        if cambios:
            cx.execute(f"UPDATE clientes SET {', '.join(k + '=?' for k in cambios)} WHERE id=? AND negocio_id=?",
                       (*cambios.values(), cid, u["negocio_id"]))
            anota(cx, u["negocio_id"], u["correo"], "cambia_cliente", cliente_id=cid, campos=sorted(cambios))
    return {"ok": True}


def _cuenta(cx, cl: dict, dias: int = 365) -> dict:
    desde = (hoy() - dt.timedelta(days=dias)).isoformat()
    movs = [{"momento": r["momento"], "tipo": "compra", "folio": r["folio"], "cargo": p(r["fiado"]), "abono": 0}
            for r in cx.execute("SELECT momento, folio, fiado FROM ventas WHERE cliente_id=? AND estado='vigente' AND fiado>0 AND momento>=?",
                                (cl["id"], desde))]
    movs += [{"momento": r["momento"], "tipo": "abono", "metodo": r["metodo"], "cargo": 0, "abono": p(r["monto"])}
             for r in cx.execute("SELECT momento, monto, metodo FROM abonos WHERE cliente_id=? AND momento>=?", (cl["id"], desde))]
    movs.sort(key=lambda m: m["momento"])
    return {"movimientos": movs}


@app.get("/api/clientes/{cid}/cuenta")
def cuenta(cid: str, lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        n = _neg(cx, u)
        s = next((x for x in P.saldos_clientes(cx, u["negocio_id"], hoy(), n["dias_credito"]) if x["id"] == cid), None)
        if not s:
            raise HTTPException(404, "No existe ese cliente.")
        compras = [{**dict(r), "total": p(r["total"]), "fiado": p(r["fiado"])} for r in cx.execute(
            "SELECT id, folio, momento, total, fiado, estado FROM ventas WHERE cliente_id=? ORDER BY momento DESC LIMIT 30", (cid,))]
        return {"cliente": _cliente_publico(s), **_cuenta(cx, s), "compras": compras}


class Abono(BaseModel):
    monto: float = Field(gt=0, le=10_000_000)
    metodo: str = Field(pattern="^(efectivo|tarjeta|transferencia)$")
    nota: str = Field("", max_length=200)


@app.post("/api/clientes/{cid}/abonos")
def abona(cid: str, d: Abono, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        cl = _uno(cx, "SELECT * FROM clientes WHERE id=? AND negocio_id=?", cid, u["negocio_id"])
        if not cl:
            raise HTTPException(404, "No existe ese cliente.")
        t = _turno(cx, u["negocio_id"])
        if d.metodo == "efectivo" and not t:
            raise HTTPException(409, "Abre la caja para recibir efectivo.")
        cx.execute("INSERT INTO abonos (id, negocio_id, cliente_id, momento, monto, metodo, turno_id, usuario, nota) VALUES (?,?,?,?,?,?,?,?,?)",
                   (nuevo_id(), u["negocio_id"], cid, _momento(), c(d.monto), d.metodo, t["id"] if t else None, u["nombre"], d.nota))
        anota(cx, u["negocio_id"], u["correo"], "abono", cliente=cl["nombre"], monto=d.monto, metodo=d.metodo)
        n = _neg(cx, u)
        s = next(x for x in P.saldos_clientes(cx, u["negocio_id"], hoy(), n["dias_credito"]) if x["id"] == cid)
    return {"saldo": p(s["saldo"])}


@app.get("/api/publico/cuenta/{token}")
def cuenta_publica(token: str):
    """Lo que ve el cliente en el enlace de su estado de cuenta (sin iniciar sesión)."""
    if len(token) < 20:
        raise HTTPException(404, "Enlace no válido.")
    with bd().tx(escritura=False) as cx:
        cl = _uno(cx, "SELECT * FROM clientes WHERE token=? AND activo=1", token)
        if not cl:
            raise HTTPException(404, "Este enlace ya no es válido.")
        n = _uno(cx, "SELECT * FROM negocios WHERE id=?", cl["negocio_id"])
        s = next(x for x in P.saldos_clientes(cx, cl["negocio_id"], hoy(), n["dias_credito"]) if x["id"] == cl["id"])
        return {"negocio": {k: n[k] for k in ("nombre", "telefono", "direccion", "datos_pago")}, "cliente": cl["nombre"],
                "saldo": p(s["saldo"]), "debe_desde": s["debe_desde"], **_cuenta(cx, cl, 120), "al": _momento()}


# ------------------------------------------------------------------ proveedores y compras
class DatosProveedor(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    contacto: str = Field("", max_length=120)
    telefono: str = Field("", max_length=20)
    dias_entrega: int = Field(3, ge=0, le=90)
    notas: str = Field("", max_length=500)


@app.get("/api/proveedores")
def proveedores(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return [dict(r) for r in cx.execute("SELECT * FROM proveedores WHERE negocio_id=? AND activo=1 ORDER BY nombre", (u["negocio_id"],))]


@app.post("/api/proveedores")
def crea_proveedor(d: DatosProveedor, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        pid = nuevo_id()
        cx.execute("INSERT INTO proveedores (id, negocio_id, nombre, contacto, telefono, dias_entrega, notas, creado) VALUES (?,?,?,?,?,?,?,?)",
                   (pid, u["negocio_id"], d.nombre.strip(), d.contacto.strip(), re.sub(r"\D", "", d.telefono), d.dias_entrega, d.notas, _momento()))
    return {"id": pid}


@app.patch("/api/proveedores/{pid}")
def cambia_proveedor(pid: str, d: DatosProveedor, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        cx.execute("UPDATE proveedores SET nombre=?, contacto=?, telefono=?, dias_entrega=?, notas=? WHERE id=? AND negocio_id=?",
                   (d.nombre.strip(), d.contacto.strip(), re.sub(r"\D", "", d.telefono), d.dias_entrega, d.notas, pid, u["negocio_id"]))
    return {"ok": True}


@app.get("/api/pedidos-sugeridos")
def pedidos(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        grupos = P.pedidos_sugeridos(cx, u["negocio_id"], hoy())
        for g in grupos:
            g["costo_estimado"] = p(g["costo_estimado"])
            for x in g["productos"]:
                x["costo"] = p(x["costo"])
        return grupos


class LineaCompra(BaseModel):
    producto_id: str
    cantidad: float = Field(gt=0, le=10_000_000)
    costo: float = Field(ge=0, le=10_000_000)     # costo unitario
    precio: float | None = Field(None, ge=0)      # nuevo precio de venta, si se quiere cambiar


class NuevaCompra(BaseModel):
    proveedor_id: str | None = None
    lineas: list[LineaCompra] = Field(min_length=1, max_length=300)
    factura: str = Field("", max_length=60)
    pagada: bool = True
    metodo: str = Field("transferencia", pattern="^(efectivo|tarjeta|transferencia)$")


@app.post("/api/compras")
def compra(d: NuevaCompra, lbs: str | None = Cookie(None)):
    """Recibir mercancía: sube la existencia y recalcula el costo promedio ponderado."""
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        total, detalle, avisos = 0, [], []
        for ln in d.lineas:
            pr = _uno(cx, "SELECT * FROM productos WHERE id=? AND negocio_id=?", ln.producto_id, u["negocio_id"])
            if not pr:
                raise HTTPException(404, "Un producto de la compra no existe.")
            costo_u = ln.costo * 100
            base = max(pr["existencia"], 0)
            nuevo_costo = (base * pr["costo"] + ln.cantidad * costo_u) / (base + ln.cantidad) if base + ln.cantidad else costo_u
            cx.execute("UPDATE productos SET costo=? WHERE id=?", (nuevo_costo, pr["id"]))
            precio = pr["precio"]
            if ln.precio is not None and c(ln.precio) != pr["precio"]:
                precio = c(ln.precio)
                cx.execute("UPDATE productos SET precio=? WHERE id=?", (precio, pr["id"]))
            if precio <= costo_u:
                avisos.append(f"{pr['nombre']}: ahora te cuesta ${ln.costo:,.2f} y lo vendes en ${precio / 100:,.2f}. Estás perdiendo.")
            elif pr["costo"] and costo_u > pr["costo"] * 1.08:
                avisos.append(f"{pr['nombre']}: el costo subió {round((costo_u / pr['costo'] - 1) * 100)} %. Revisa el precio de venta.")
            if not pr["controla_inventario"]:
                cx.execute("UPDATE productos SET controla_inventario=1 WHERE id=? AND unidad!='servicio'", (pr["id"],))
            _mueve(cx, u["negocio_id"], pr["id"], "compra", ln.cantidad, costo_u, d.factura or "compra", u["nombre"])
            if d.proveedor_id:
                cx.execute("UPDATE productos SET proveedor_id=COALESCE(proveedor_id, ?) WHERE id=?", (d.proveedor_id, pr["id"]))
            sub = round(ln.cantidad * costo_u)
            total += sub
            detalle.append({"producto": pr["nombre"], "cantidad": ln.cantidad, "costo": ln.costo, "importe": p(sub)})
        cid = nuevo_id()
        cx.execute("INSERT INTO compras (id, negocio_id, proveedor_id, momento, total, factura, pagada, usuario, lineas) VALUES (?,?,?,?,?,?,?,?,?)",
                   (cid, u["negocio_id"], d.proveedor_id, _momento(), total, d.factura, int(d.pagada), u["nombre"], json.dumps(detalle)))
        if d.pagada and d.metodo == "efectivo":
            t = _turno(cx, u["negocio_id"])
            if t:
                cx.execute("INSERT INTO gastos (id, negocio_id, momento, categoria, concepto, monto, metodo, turno_id, usuario) VALUES (?,?,?,?,?,?,?,?,?)",
                           (nuevo_id(), u["negocio_id"], _momento(), "Pago a proveedor (caja)", f"Compra {d.factura}".strip(), total, "efectivo",
                            t["id"], u["nombre"]))
        anota(cx, u["negocio_id"], u["correo"], "compra", total=p(total), productos=len(detalle))
    return {"id": cid, "total": p(total), "avisos": avisos}


@app.get("/api/compras")
def lista_compras(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return [{**dict(r), "total": p(r["total"]), "lineas": json.loads(r["lineas"])} for r in cx.execute(
            "SELECT c.*, pr.nombre proveedor FROM compras c LEFT JOIN proveedores pr ON pr.id=c.proveedor_id WHERE c.negocio_id=? "
            "ORDER BY c.momento DESC LIMIT 60", (u["negocio_id"],))]


# ------------------------------------------------------------------ gastos
class NuevoGasto(BaseModel):
    categoria: str = Field(min_length=2, max_length=60)
    concepto: str = Field(min_length=2, max_length=160)
    monto: float = Field(gt=0, le=10_000_000)
    metodo: str = Field("efectivo", pattern="^(efectivo|tarjeta|transferencia)$")
    fecha: str | None = None


@app.get("/api/gastos")
def gastos(periodo: str | None = None, lbs: str | None = Cookie(None)):
    per = periodo or hoy().isoformat()[:7]
    if not re.match(r"^\d{4}-\d{2}$", per):
        raise HTTPException(422, "Periodo no válido.")
    a, m = map(int, per.split("-"))
    fin = dt.date(a + (m == 12), m % 12 + 1, 1)
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return {"categorias": CATEGORIAS_GASTO, "gastos": [{**dict(r), "monto": p(r["monto"])} for r in cx.execute(
            "SELECT * FROM gastos WHERE negocio_id=? AND momento>=? AND momento<? ORDER BY momento DESC", (u["negocio_id"], f"{per}-01", fin.isoformat()))]}


@app.post("/api/gastos")
def gasta(d: NuevoGasto, lbs: str | None = Cookie(None)):
    with bd().tx() as cx:
        u = _sesion(cx, lbs)
        t = _turno(cx, u["negocio_id"])
        if u["rol"] == "cajero" and d.metodo != "efectivo":
            raise HTTPException(403, "Un cajero solo registra salidas de efectivo de la caja.")
        if d.metodo == "efectivo" and not t and not d.fecha:
            raise HTTPException(409, "Abre la caja para sacar efectivo, o indica la fecha si fue fuera de caja.")
        momento = f"{d.fecha}T12:00:00" if d.fecha else _momento()
        cx.execute("INSERT INTO gastos (id, negocio_id, momento, categoria, concepto, monto, metodo, turno_id, usuario) VALUES (?,?,?,?,?,?,?,?,?)",
                   (nuevo_id(), u["negocio_id"], momento, d.categoria, d.concepto, c(d.monto), d.metodo,
                    t["id"] if t and d.metodo == "efectivo" and not d.fecha else None, u["nombre"]))
        anota(cx, u["negocio_id"], u["correo"], "gasto", categoria=d.categoria, monto=d.monto)
    return {"ok": True}


# ------------------------------------------------------------------ pulso y reportes
def _pulso_publico(r: dict) -> dict:
    def dinero(d):
        return {k: (p(v) if k not in ("tickets", "clientes") else v) for k, v in d.items()}
    r["hoy"], r["semana_pasada"], r["mes"], r["mes_anterior_mismo_dia"] = map(dinero, (r["hoy"], r["semana_pasada"], r["mes"], r["mes_anterior_mismo_dia"]))
    r["inventario"] = {k: (p(v) if k in ("detenido", "valor") else v) for k, v in r["inventario"].items()}
    r["fiado"] = dinero(r["fiado"])
    r["calor"] = [[p(x) for x in fila] for fila in r["calor"]]
    for t in r["top"]:
        t["venta"], t["utilidad"] = p(t["venta"]), p(t["utilidad"])
    a = r["alertas"]
    for x in a["cancelaciones"]:
        x["total"] = p(x["total"])
    for x in a["diferencias"]:
        x["diferencia"] = p(x["diferencia"])
    for x in a["descuentos_autorizados"]:
        x["descuento"], x["total"] = p(x["descuento"]), p(x["total"])
    a["mermas"] = p(a["mermas"])
    if r["turno"]:
        r["turno"]["fondo"] = p(r["turno"]["fondo"])
    return r


@app.get("/api/pulso")
def ver_pulso(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return _pulso_publico(P.pulso(cx, u["negocio_id"], hoy(), ahora().replace(tzinfo=None)))


@app.get("/api/reportes/{periodo}")
def reporte(periodo: str, lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        return reportes.publico(reportes.mes(cx, u["negocio_id"], periodo))


@app.get("/api/reportes/{periodo}/excel")
def reporte_excel(periodo: str, lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno", "encargado")
        n = _neg(cx, u)
        datos = reportes.mes(cx, u["negocio_id"], periodo)
        return _descarga(f"Libreta {periodo} para el contador.xlsx", reportes.excel(cx, u["negocio_id"], n, periodo, datos),
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/bitacora")
def bitacora(lbs: str | None = Cookie(None)):
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno")
        return {"verificacion": verifica_bitacora(cx, u["negocio_id"]),
                "eventos": [{**dict(r), "detalle": json.loads(r["detalle"])} for r in
                            cx.execute("SELECT * FROM bitacora WHERE negocio_id=? ORDER BY seq DESC LIMIT 300", (u["negocio_id"],))]}


@app.get("/api/respaldo")
def respaldo(lbs: str | None = Cookie(None)):
    if MODO == "nube":
        raise HTTPException(404, "En la nube los respaldos los hace el servidor.")
    with bd().tx(escritura=False) as cx:
        u = _sesion(cx, lbs)
        _rol(u, "dueno")
    tmp = Path(tempfile.mkdtemp()) / f"respaldo-libreta-{hoy().isoformat()}.sqlite3"
    bd().respaldo(str(tmp))
    return FileResponse(tmp, filename=tmp.name, media_type="application/octet-stream")


# ------------------------------------------------------------------ interfaz web
if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{ruta:path}", include_in_schema=False)
    def spa(ruta: str):
        archivo = (WEB / ruta).resolve()
        if ruta and archivo.is_file() and WEB.resolve() in archivo.parents:
            return FileResponse(archivo)
        return FileResponse(WEB / "index.html")
