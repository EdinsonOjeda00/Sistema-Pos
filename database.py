# -*- coding: utf-8 -*-
"""
Capa de acceso a datos. Usa SQLite (incluido en Python, sin instalaciones).
Todas las operaciones de inventario y facturacion se ejecutan dentro de
transacciones para que el stock nunca quede descuadrado.
"""
from __future__ import annotations

import os
import sqlite3
import shutil
from datetime import datetime, date, timedelta
from typing import Any, Iterable, Optional

from config import CONFIG

ESQUEMA = [
    # ------------------------------------------------------------ usuarios
    """
    CREATE TABLE IF NOT EXISTS usuarios (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario       TEXT NOT NULL UNIQUE,
        clave_hash    TEXT NOT NULL,
        nombre        TEXT NOT NULL,
        perfil        TEXT NOT NULL DEFAULT 'vendedor',
        activo        INTEGER NOT NULL DEFAULT 1,
        creado        TEXT NOT NULL
    )
    """,
    # ----------------------------------------------------------- categorias
    """
    CREATE TABLE IF NOT EXISTS categorias (
        id     INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE,
        padre  INTEGER REFERENCES categorias(id)
    )
    """,
    # ------------------------------------------------------------ productos
    """
    CREATE TABLE IF NOT EXISTS productos (
        id                 INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo_barras      TEXT NOT NULL UNIQUE,
        codigo_interno     TEXT,
        nombre             TEXT NOT NULL,
        descripcion        TEXT DEFAULT '',
        categoria          TEXT DEFAULT 'General',
        marca              TEXT DEFAULT '',
        referencia         TEXT DEFAULT '',
        unidad             TEXT DEFAULT 'Unidad',
        costo              REAL NOT NULL DEFAULT 0,
        precio_venta       REAL NOT NULL DEFAULT 0,
        impuesto_tarifa    REAL NOT NULL DEFAULT 19,
        stock              REAL NOT NULL DEFAULT 0,
        stock_minimo       REAL NOT NULL DEFAULT 5,
        ubicacion          TEXT DEFAULT '',
        proveedor_id       INTEGER REFERENCES proveedores(id),
        activo             INTEGER NOT NULL DEFAULT 1,
        creado             TEXT NOT NULL,
        actualizado        TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_prod_barras ON productos(codigo_barras)",
    "CREATE INDEX IF NOT EXISTS idx_prod_nombre ON productos(nombre)",
    # ------------------------------------------------------------ clientes
    """
    CREATE TABLE IF NOT EXISTS clientes (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        identificacion  TEXT DEFAULT '',
        nombre          TEXT NOT NULL,
        telefono        TEXT DEFAULT '',
        direccion       TEXT DEFAULT '',
        correo          TEXT DEFAULT '',
        ciudad          TEXT DEFAULT '',
        tipo            TEXT DEFAULT 'Cliente',
        cupo_credito    REAL DEFAULT 0,
        notas           TEXT DEFAULT '',
        creado          TEXT NOT NULL
    )
    """,
    # ---------------------------------------------------------- proveedores
    """
    CREATE TABLE IF NOT EXISTS proveedores (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        identificacion  TEXT DEFAULT '',
        nombre          TEXT NOT NULL,
        contacto        TEXT DEFAULT '',
        telefono        TEXT DEFAULT '',
        direccion       TEXT DEFAULT '',
        correo          TEXT DEFAULT '',
        ciudad          TEXT DEFAULT '',
        notas           TEXT DEFAULT '',
        creado          TEXT NOT NULL
    )
    """,
    # ---------------------------------------------------------- movimientos
    """
    CREATE TABLE IF NOT EXISTS movimientos (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha          TEXT NOT NULL,
        producto_id    INTEGER NOT NULL REFERENCES productos(id),
        tipo           TEXT NOT NULL,
        cantidad       REAL NOT NULL,
        saldo          REAL NOT NULL,
        costo_unitario REAL DEFAULT 0,
        referencia     TEXT DEFAULT '',
        origen         TEXT DEFAULT '',
        origen_id      INTEGER,
        usuario        TEXT DEFAULT '',
        observacion    TEXT DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_mov_producto ON movimientos(producto_id)",
    "CREATE INDEX IF NOT EXISTS idx_mov_fecha ON movimientos(fecha)",
    # ------------------------------------------------------------- facturas
    """
    CREATE TABLE IF NOT EXISTS facturas (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        numero            TEXT NOT NULL UNIQUE,
        fecha             TEXT NOT NULL,
        cliente_id        INTEGER REFERENCES clientes(id),
        cliente_nombre    TEXT NOT NULL,
        cliente_doc       TEXT DEFAULT '',
        cliente_tel       TEXT DEFAULT '',
        cliente_dir       TEXT DEFAULT '',
        cliente_correo    TEXT DEFAULT '',
        subtotal          REAL NOT NULL DEFAULT 0,
        descuento_valor   REAL NOT NULL DEFAULT 0,
        descuento_pct     REAL NOT NULL DEFAULT 0,
        impuesto_valor    REAL NOT NULL DEFAULT 0,
        impuesto_tarifa   REAL NOT NULL DEFAULT 0,
        total             REAL NOT NULL DEFAULT 0,
        costo_total       REAL NOT NULL DEFAULT 0,
        utilidad          REAL NOT NULL DEFAULT 0,
        forma_pago        TEXT DEFAULT 'Efectivo',
        estado            TEXT DEFAULT 'Pagada',
        observaciones     TEXT DEFAULT '',
        usuario           TEXT DEFAULT '',
        anulada           INTEGER NOT NULL DEFAULT 0,
        creado            TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_fac_fecha ON facturas(fecha)",
    """
    CREATE TABLE IF NOT EXISTS factura_detalle (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        factura_id     INTEGER NOT NULL REFERENCES facturas(id) ON DELETE CASCADE,
        producto_id    INTEGER NOT NULL REFERENCES productos(id),
        codigo_barras  TEXT DEFAULT '',
        descripcion    TEXT NOT NULL,
        unidad         TEXT DEFAULT 'Unidad',
        cantidad       REAL NOT NULL,
        precio_unitario REAL NOT NULL,
        descuento_pct  REAL NOT NULL DEFAULT 0,
        impuesto_tarifa REAL NOT NULL DEFAULT 0,
        subtotal       REAL NOT NULL DEFAULT 0,
        impuesto_valor REAL NOT NULL DEFAULT 0,
        total          REAL NOT NULL DEFAULT 0,
        costo_unitario REAL NOT NULL DEFAULT 0
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_det_factura ON factura_detalle(factura_id)",
    # ------------------------------------------------------------- compras
    """
    CREATE TABLE IF NOT EXISTS compras (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        numero          TEXT NOT NULL,
        fecha           TEXT NOT NULL,
        proveedor_id    INTEGER REFERENCES proveedores(id),
        proveedor_nombre TEXT DEFAULT '',
        factura_proveedor TEXT DEFAULT '',
        subtotal        REAL NOT NULL DEFAULT 0,
        impuesto_valor  REAL NOT NULL DEFAULT 0,
        total           REAL NOT NULL DEFAULT 0,
        forma_pago      TEXT DEFAULT 'Efectivo',
        estado          TEXT DEFAULT 'Recibida',
        observaciones   TEXT DEFAULT '',
        usuario         TEXT DEFAULT '',
        creado          TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS compra_detalle (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        compra_id      INTEGER NOT NULL REFERENCES compras(id) ON DELETE CASCADE,
        producto_id    INTEGER NOT NULL REFERENCES productos(id),
        codigo_barras  TEXT DEFAULT '',
        descripcion    TEXT NOT NULL,
        cantidad       REAL NOT NULL,
        costo_unitario REAL NOT NULL,
        total          REAL NOT NULL DEFAULT 0
    )
    """,
    # --------------------------------------------------------- consecutivos
    """
    CREATE TABLE IF NOT EXISTS consecutivos (
        nombre   TEXT PRIMARY KEY,
        valor    INTEGER NOT NULL DEFAULT 0
    )
    """,
    # ------------------------------------------------------ caja / historial
    """
    CREATE TABLE IF NOT EXISTS historial (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha     TEXT NOT NULL,
        usuario   TEXT NOT NULL,
        accion    TEXT NOT NULL,
        modulo    TEXT NOT NULL,
        detalle   TEXT DEFAULT '',
        equipo    TEXT DEFAULT ''
    )
    """,
    # ------------------------------------------------------------- gastos
    """
    CREATE TABLE IF NOT EXISTS gastos (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha       TEXT NOT NULL,
        concepto    TEXT NOT NULL,
        categoria   TEXT DEFAULT 'General',
        valor       REAL NOT NULL DEFAULT 0,
        forma_pago  TEXT DEFAULT 'Efectivo',
        usuario     TEXT DEFAULT '',
        creado      TEXT NOT NULL
    )
    """,
]


class BaseDatos:
    """Envoltura delgada sobre sqlite3 con utilidades de consulta."""

    def __init__(self, ruta: Optional[str] = None):
        self.ruta = ruta or CONFIG.ruta_bd
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        self._cnx: Optional[sqlite3.Connection] = None

    # -------------------------------------------------------- conexion
    @property
    def cnx(self) -> sqlite3.Connection:
        if self._cnx is None:
            self._cnx = sqlite3.connect(self.ruta)
            self._cnx.row_factory = sqlite3.Row
            self._cnx.execute("PRAGMA foreign_keys = ON")
            self._cnx.execute("PRAGMA journal_mode = WAL")
        return self._cnx

    def cerrar(self) -> None:
        if self._cnx is not None:
            self._cnx.commit()
            self._cnx.close()
            self._cnx = None

    def crear_esquema(self) -> None:
        for sentencia in ESQUEMA:
            self.cnx.execute(sentencia)
        self.cnx.commit()

    def ejecutar(self, sql: str, params: Iterable = ()) -> sqlite3.Cursor:
        cur = self.cnx.execute(sql, tuple(params))
        self.cnx.commit()
        return cur

    def uno(self, sql: str, params: Iterable = ()):
        cur = self.cnx.execute(sql, tuple(params))
        fila = cur.fetchone()
        return dict(fila) if fila else None

    def todos(self, sql: str, params: Iterable = ()) -> list:
        cur = self.cnx.execute(sql, tuple(params))
        return [dict(f) for f in cur.fetchall()]

    def escalar(self, sql: str, params: Iterable = (), defecto=0):
        cur = self.cnx.execute(sql, tuple(params))
        fila = cur.fetchone()
        if not fila:
            return defecto
        valor = fila[0]
        return defecto if valor is None else valor

    # -------------------------------------------------------- utilidades
    def siguiente_consecutivo(self, nombre: str) -> int:
        """Devuelve el siguiente numero de una serie y lo deja reservado."""
        self.cnx.execute(
            "INSERT INTO consecutivos(nombre, valor) VALUES(?, 1) "
            "ON CONFLICT(nombre) DO UPDATE SET valor = valor + 1",
            (nombre,),
        )
        self.cnx.commit()
        return int(self.escalar("SELECT valor FROM consecutivos WHERE nombre=?", (nombre,), 1))

    def respaldar(self, destino: Optional[str] = None) -> str:
        """Copia de seguridad consistente de la base de datos."""
        marca = datetime.now().strftime("%Y%m%d_%H%M%S")
        destino = destino or os.path.join(CONFIG.ruta_respaldos, f"respaldo_{marca}.db")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        self.cnx.commit()
        destino_cnx = sqlite3.connect(destino)
        with destino_cnx:
            self.cnx.backup(destino_cnx)
        destino_cnx.close()
        return destino

    def restaurar(self, origen: str) -> None:
        if not os.path.exists(origen):
            raise FileNotFoundError(origen)
        self.cerrar()
        shutil.copy2(origen, self.ruta)
        self.cnx  # reconecta


BD = BaseDatos()
