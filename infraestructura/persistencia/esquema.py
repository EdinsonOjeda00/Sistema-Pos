# -*- coding: utf-8 -*-
"""
Esquema de la base de datos SQLite.

Se mantiene aparte de los repositorios para que agregar una tabla o un indice
no obligue a tocar el codigo que lee y escribe. Coincide con el esquema que ya
usa el sistema, de modo que ambas versiones comparten la misma base.
"""
from __future__ import annotations

SENTENCIAS = [
    """CREATE TABLE IF NOT EXISTS usuarios (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario       TEXT NOT NULL UNIQUE,
        clave_hash    TEXT NOT NULL,
        nombre        TEXT NOT NULL,
        perfil        TEXT NOT NULL DEFAULT 'vendedor',
        activo        INTEGER NOT NULL DEFAULT 1,
        creado        TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS productos (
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
        es_demo            INTEGER NOT NULL DEFAULT 0,
        creado             TEXT NOT NULL,
        actualizado        TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_prod_barras ON productos(codigo_barras)",
    "CREATE INDEX IF NOT EXISTS idx_prod_nombre ON productos(nombre)",
    """CREATE TABLE IF NOT EXISTS clientes (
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
        creado          TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS proveedores (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        identificacion  TEXT DEFAULT '',
        nombre          TEXT NOT NULL,
        contacto        TEXT DEFAULT '',
        telefono        TEXT DEFAULT '',
        direccion       TEXT DEFAULT '',
        correo          TEXT DEFAULT '',
        ciudad          TEXT DEFAULT '',
        notas           TEXT DEFAULT '',
        creado          TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS movimientos (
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
        observacion    TEXT DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_mov_producto ON movimientos(producto_id)",
    "CREATE INDEX IF NOT EXISTS idx_mov_fecha ON movimientos(fecha)",
    """CREATE TABLE IF NOT EXISTS facturas (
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
        creado            TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_fac_fecha ON facturas(fecha)",
    """CREATE TABLE IF NOT EXISTS factura_detalle (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        factura_id      INTEGER NOT NULL REFERENCES facturas(id) ON DELETE CASCADE,
        producto_id     INTEGER NOT NULL REFERENCES productos(id),
        codigo_barras   TEXT DEFAULT '',
        descripcion     TEXT NOT NULL,
        unidad          TEXT DEFAULT 'Unidad',
        cantidad        REAL NOT NULL,
        precio_unitario REAL NOT NULL,
        descuento_pct   REAL NOT NULL DEFAULT 0,
        impuesto_tarifa REAL NOT NULL DEFAULT 0,
        subtotal        REAL NOT NULL DEFAULT 0,
        impuesto_valor  REAL NOT NULL DEFAULT 0,
        total           REAL NOT NULL DEFAULT 0,
        costo_unitario  REAL NOT NULL DEFAULT 0)""",
    "CREATE INDEX IF NOT EXISTS idx_det_factura ON factura_detalle(factura_id)",
    """CREATE TABLE IF NOT EXISTS compras (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        numero            TEXT NOT NULL,
        fecha             TEXT NOT NULL,
        proveedor_id      INTEGER REFERENCES proveedores(id),
        proveedor_nombre  TEXT DEFAULT '',
        factura_proveedor TEXT DEFAULT '',
        subtotal          REAL NOT NULL DEFAULT 0,
        impuesto_valor    REAL NOT NULL DEFAULT 0,
        total             REAL NOT NULL DEFAULT 0,
        forma_pago        TEXT DEFAULT 'Efectivo',
        estado            TEXT DEFAULT 'Recibida',
        observaciones     TEXT DEFAULT '',
        usuario           TEXT DEFAULT '',
        creado            TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS compra_detalle (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        compra_id      INTEGER NOT NULL REFERENCES compras(id) ON DELETE CASCADE,
        producto_id    INTEGER NOT NULL REFERENCES productos(id),
        codigo_barras  TEXT DEFAULT '',
        descripcion    TEXT NOT NULL,
        cantidad       REAL NOT NULL,
        costo_unitario REAL NOT NULL,
        total          REAL NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS consecutivos (
        nombre TEXT PRIMARY KEY,
        valor  INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS historial (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha   TEXT NOT NULL,
        usuario TEXT NOT NULL,
        accion  TEXT NOT NULL,
        modulo  TEXT NOT NULL,
        detalle TEXT DEFAULT '',
        equipo  TEXT DEFAULT '')""",
]


# Codigos del catalogo de ejemplo con el que se prueba el sistema.
# Son los mismos barcos que crea servicios._cargar_demo: si alla cambian, hay
# que cambiarlos aqui tambien, porque el marcado y el borrado se apoyan en esta
# lista. Se listan en un solo lugar para que ninguno lo adivine por su cuenta.
CODIGOS_DEMO = (
    # Aires acondicionados
    "7702001000011", "7702001000028",
    # Refrigeracion
    "7702002000010", "7702002000027",
    # Refrigerantes
    "7702003000019", "7702003000026",
    # Repuestos
    "7702004000018", "7702004000025", "7702004000032",
    # Herramientas
    "7702005000017", "7702005000024", "7702005000031",
    # Accesorios
    "7702006000016", "7702006000023",
    # Ferreteria
    "7702007000015", "7702007000022", "7702007000039",
)


def crear(conexion) -> None:
    """Crea todas las tablas e indices si no existen."""
    for sentencia in SENTENCIAS:
        conexion.cnx.execute(sentencia)
    conexion.cnx.commit()


def migrar_columnas_nuevas(conexion) -> None:
    """
    Agrega columnas nuevas a bases ya existentes.

    Las bases creadas con una version anterior no tienen estas columnas, y
    CREATE TABLE IF NOT EXISTS no las agrega. Se hace aqui para que actualizar
    el sistema no obligue a recrear la base ni a perder datos. Es idempotente.
    """
    pendientes = (
        ("productos", "es_demo",
         "ALTER TABLE productos ADD COLUMN es_demo INTEGER NOT NULL DEFAULT 0"),
    )
    for tabla, columna, sentencia in pendientes:
        if columna not in _columnas(conexion, tabla):
            conexion.cnx.execute(sentencia)
    conexion.cnx.commit()


def _columnas(conexion, tabla: str) -> list:
    filas = conexion.cnx.execute("PRAGMA table_info(" + tabla + ")").fetchall()
    return [f[1] for f in filas]


def marcar_catalogo_demo(conexion, codigos=CODIGOS_DEMO) -> int:
    """
    Marca como demostracion los productos cuyo codigo esta en la lista.

    Solo marca filas que existan: si un codigo no esta en el catalogo, no pasa
    nada. Los productos reales (cualquier codigo fuera de la lista) quedan con
    es_demo = 0 y nunca se tocan. Es idempotente.
    """
    total = 0
    for codigo in codigos:
        cursor = conexion.cnx.execute(
            "UPDATE productos SET es_demo=1 WHERE codigo_barras=? "
            "AND COALESCE(es_demo, 0) = 0", (codigo,))
        total += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
    conexion.cnx.commit()
    return total
