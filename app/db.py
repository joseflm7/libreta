"""Base de datos (SQLite en modo WAL). Las escrituras van de una en una con un candado.

Las ventas nunca se borran (se cancelan con motivo) y la bitácora es un libro encadenado con SHA-256 que nadie puede
editar: así el dueño ve cancelaciones, descuentos y diferencias de caja aunque no esté en el negocio.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS negocios (
    id TEXT PRIMARY KEY, nombre TEXT NOT NULL, giro TEXT NOT NULL DEFAULT '', telefono TEXT NOT NULL DEFAULT '',
    direccion TEXT NOT NULL DEFAULT '', rfc TEXT NOT NULL DEFAULT '', mensaje_ticket TEXT NOT NULL DEFAULT '¡Gracias por su compra!',
    datos_pago TEXT NOT NULL DEFAULT '',                -- CLABE o liga de pago que ve el cliente en su estado de cuenta
    descuento_libre REAL NOT NULL DEFAULT 10,           -- % de descuento que un cajero puede dar sin autorización
    dias_credito INTEGER NOT NULL DEFAULT 15,
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usuarios (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL REFERENCES negocios(id),
    correo TEXT NOT NULL UNIQUE, nombre TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('dueno', 'encargado', 'cajero')),
    hash TEXT NOT NULL, activo INTEGER NOT NULL DEFAULT 1, creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proveedores (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL REFERENCES negocios(id), nombre TEXT NOT NULL,
    contacto TEXT NOT NULL DEFAULT '', telefono TEXT NOT NULL DEFAULT '', dias_entrega INTEGER NOT NULL DEFAULT 3,
    notas TEXT NOT NULL DEFAULT '', activo INTEGER NOT NULL DEFAULT 1, creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS productos (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL REFERENCES negocios(id),
    nombre TEXT NOT NULL, codigo TEXT NOT NULL DEFAULT '', categoria TEXT NOT NULL DEFAULT 'General',
    unidad TEXT NOT NULL DEFAULT 'pieza' CHECK (unidad IN ('pieza', 'kg', 'litro', 'metro', 'servicio')),
    precio INTEGER NOT NULL,                             -- centavos, IVA incluido
    costo REAL NOT NULL DEFAULT 0,                       -- costo promedio ponderado en centavos
    existencia REAL NOT NULL DEFAULT 0, minimo REAL NOT NULL DEFAULT 0,
    proveedor_id TEXT REFERENCES proveedores(id),
    controla_inventario INTEGER NOT NULL DEFAULT 1,
    favorito INTEGER NOT NULL DEFAULT 0,
    activo INTEGER NOT NULL DEFAULT 1, creado TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS productos_codigo ON productos (negocio_id, codigo);
CREATE TABLE IF NOT EXISTS clientes (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL REFERENCES negocios(id), nombre TEXT NOT NULL,
    telefono TEXT NOT NULL DEFAULT '', limite_credito INTEGER NOT NULL DEFAULT 0, notas TEXT NOT NULL DEFAULT '',
    token TEXT NOT NULL UNIQUE,                          -- enlace público a su estado de cuenta
    activo INTEGER NOT NULL DEFAULT 1, creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turnos (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL REFERENCES negocios(id),
    abrio TEXT NOT NULL, abierto TEXT NOT NULL, fondo INTEGER NOT NULL,
    cerro TEXT, cerrado TEXT, esperado INTEGER, contado INTEGER, diferencia INTEGER, desglose TEXT NOT NULL DEFAULT '{}',
    nota TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ventas (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL REFERENCES negocios(id), folio INTEGER NOT NULL,
    momento TEXT NOT NULL, turno_id TEXT REFERENCES turnos(id), usuario_id TEXT NOT NULL,
    cliente_id TEXT REFERENCES clientes(id),
    subtotal INTEGER NOT NULL, descuento INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL, costo INTEGER NOT NULL DEFAULT 0,
    efectivo INTEGER NOT NULL DEFAULT 0, tarjeta INTEGER NOT NULL DEFAULT 0, transferencia INTEGER NOT NULL DEFAULT 0,
    fiado INTEGER NOT NULL DEFAULT 0, cambio INTEGER NOT NULL DEFAULT 0,
    autorizo TEXT, estado TEXT NOT NULL DEFAULT 'vigente' CHECK (estado IN ('vigente', 'cancelada')),
    cancelada TEXT, cancelo TEXT, motivo TEXT NOT NULL DEFAULT '',
    UNIQUE (negocio_id, folio)
);
CREATE INDEX IF NOT EXISTS ventas_momento ON ventas (negocio_id, momento);
CREATE TABLE IF NOT EXISTS venta_lineas (
    id INTEGER PRIMARY KEY, venta_id TEXT NOT NULL REFERENCES ventas(id), producto_id TEXT REFERENCES productos(id),
    nombre TEXT NOT NULL, cantidad REAL NOT NULL, precio INTEGER NOT NULL, descuento INTEGER NOT NULL DEFAULT 0,
    importe INTEGER NOT NULL, costo REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS lineas_producto ON venta_lineas (producto_id);
CREATE TABLE IF NOT EXISTS movimientos (
    id INTEGER PRIMARY KEY, negocio_id TEXT NOT NULL, producto_id TEXT NOT NULL REFERENCES productos(id),
    momento TEXT NOT NULL, tipo TEXT NOT NULL,           -- venta, cancelacion, compra, ajuste, merma, alta
    cantidad REAL NOT NULL, existencia REAL NOT NULL, costo REAL NOT NULL DEFAULT 0,
    referencia TEXT NOT NULL DEFAULT '', motivo TEXT NOT NULL DEFAULT '', usuario TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS movimientos_producto ON movimientos (producto_id, momento);
CREATE TABLE IF NOT EXISTS compras (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL, proveedor_id TEXT REFERENCES proveedores(id), momento TEXT NOT NULL,
    total INTEGER NOT NULL, factura TEXT NOT NULL DEFAULT '', pagada INTEGER NOT NULL DEFAULT 1, usuario TEXT NOT NULL,
    lineas TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS abonos (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL, cliente_id TEXT NOT NULL REFERENCES clientes(id), momento TEXT NOT NULL,
    monto INTEGER NOT NULL, metodo TEXT NOT NULL, turno_id TEXT, usuario TEXT NOT NULL, nota TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS gastos (
    id TEXT PRIMARY KEY, negocio_id TEXT NOT NULL, momento TEXT NOT NULL, categoria TEXT NOT NULL, concepto TEXT NOT NULL,
    monto INTEGER NOT NULL, metodo TEXT NOT NULL DEFAULT 'efectivo', turno_id TEXT, usuario TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bitacora (
    seq INTEGER PRIMARY KEY, negocio_id TEXT NOT NULL, cliente_id TEXT, usuario TEXT NOT NULL,
    accion TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '{}', momento TEXT NOT NULL, hash_prev TEXT NOT NULL, hash TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS bitacora_sin_cambios BEFORE UPDATE ON bitacora
BEGIN SELECT RAISE(ABORT, 'La bitácora no se puede modificar.'); END;
CREATE TRIGGER IF NOT EXISTS bitacora_sin_borrar BEFORE DELETE ON bitacora
BEGIN SELECT RAISE(ABORT, 'La bitácora no se puede borrar.'); END;
CREATE TRIGGER IF NOT EXISTS ventas_sin_borrar BEFORE DELETE ON ventas
BEGIN SELECT RAISE(ABORT, 'Las ventas no se borran; se cancelan con motivo.'); END;
CREATE TABLE IF NOT EXISTS sesiones (token_hash TEXT PRIMARY KEY, usuario_id TEXT NOT NULL, expira TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS intentos (clave TEXT NOT NULL, momento TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS intentos_clave ON intentos (clave, momento);
"""


def nuevo_id() -> str:
    return uuid.uuid4().hex


class BaseDatos:
    def __init__(self, ruta: str):
        self.ruta = ruta
        self._candado = threading.RLock()
        if ruta != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)

    def conexion(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.ruta, timeout=30, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=FULL")
        return c

    @contextmanager
    def tx(self, escritura: bool = True) -> Iterator[sqlite3.Connection]:
        c = self.conexion()
        try:
            if escritura:
                with self._candado:
                    c.execute("BEGIN IMMEDIATE")
                    try:
                        yield c
                        c.execute("COMMIT")
                    except BaseException as e:
                        c.execute("COMMIT" if getattr(e, "confirmar", False) else "ROLLBACK")
                        raise
            else:
                yield c
        finally:
            c.close()

    def crea_esquema(self) -> None:
        c = self.conexion()
        try:
            c.executescript(ESQUEMA)
        finally:
            c.close()

    def respaldo(self, destino: str) -> None:
        origen = self.conexion()
        copia = sqlite3.connect(destino)
        try:
            with self._candado:
                origen.backup(copia)
        finally:
            copia.close()
            origen.close()


_bd: BaseDatos | None = None


def bd() -> BaseDatos:
    global _bd
    ruta = os.environ.get("LIBRETA_DB", "libreta.sqlite3")
    if _bd is None or _bd.ruta != ruta:
        _bd = BaseDatos(ruta)
        _bd.crea_esquema()
    return _bd


def ajuste(c: sqlite3.Connection, clave: str, defecto: str = "") -> str:
    r = c.execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
    return r["valor"] if r else defecto


def guarda_ajuste(c: sqlite3.Connection, clave: str, valor: str) -> None:
    c.execute("INSERT INTO ajustes(clave, valor) VALUES(?, ?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
              (clave, valor))
