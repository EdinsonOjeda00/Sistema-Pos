# -*- coding: utf-8 -*-
"""
Esquema de la base de datos SQLite y migraciones idempotentes.

Se mantiene aparte de los repositorios para que agregar una tabla o un indice
no obligue a tocar el codigo que lee y escribe.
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
    """CREATE TABLE IF NOT EXISTS categorias (
        id     INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE,
        padre  INTEGER REFERENCES categorias(id))""",
    """CREATE TABLE IF NOT EXISTS taxes (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo  TEXT NOT NULL UNIQUE,
        nombre  TEXT NOT NULL,
        tarifa  REAL NOT NULL DEFAULT 0,
        tipo    TEXT NOT NULL DEFAULT 'IVA',
        activo  INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS price_lists (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre        TEXT NOT NULL UNIQUE,
        descripcion   TEXT DEFAULT '',
        descuento_pct REAL NOT NULL DEFAULT 0,
        activa        INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS proveedores (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo_identificacion TEXT DEFAULT 'NIT',
        identificacion      TEXT DEFAULT '',
        nombre              TEXT NOT NULL,
        contacto            TEXT DEFAULT '',
        telefono            TEXT DEFAULT '',
        direccion           TEXT DEFAULT '',
        correo              TEXT DEFAULT '',
        ciudad              TEXT DEFAULT '',
        regimen             TEXT DEFAULT '',
        condiciones_pago    TEXT DEFAULT 'Contado',
        dias_credito        INTEGER DEFAULT 0,
        notas               TEXT DEFAULT '',
        creado              TEXT NOT NULL)""",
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
        impuesto_id        INTEGER REFERENCES taxes(id),
        stock              REAL NOT NULL DEFAULT 0,
        stock_minimo       REAL NOT NULL DEFAULT 5,
        stock_maximo       REAL NOT NULL DEFAULT 0,
        ubicacion          TEXT DEFAULT '',
        proveedor_id       INTEGER REFERENCES proveedores(id),
        activo             INTEGER NOT NULL DEFAULT 1,
        es_demo            INTEGER NOT NULL DEFAULT 0,
        creado             TEXT NOT NULL,
        actualizado        TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_prod_barras ON productos(codigo_barras)",
    "CREATE INDEX IF NOT EXISTS idx_prod_nombre ON productos(nombre)",
    """CREATE TABLE IF NOT EXISTS product_prices (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE CASCADE,
        lista_id    INTEGER NOT NULL REFERENCES price_lists(id) ON DELETE CASCADE,
        precio      REAL NOT NULL DEFAULT 0,
        UNIQUE(producto_id, lista_id))""",
    """CREATE TABLE IF NOT EXISTS clientes (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo_identificacion TEXT DEFAULT 'CC',
        identificacion      TEXT DEFAULT '',
        nombre              TEXT NOT NULL,
        telefono            TEXT DEFAULT '',
        direccion           TEXT DEFAULT '',
        correo              TEXT DEFAULT '',
        ciudad              TEXT DEFAULT '',
        tipo                TEXT DEFAULT 'Cliente',
        responsabilidades   TEXT DEFAULT '',
        cupo_credito        REAL DEFAULT 0,
        estado              TEXT DEFAULT 'Activo',
        notas               TEXT DEFAULT '',
        creado              TEXT NOT NULL)""",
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
    """CREATE TABLE IF NOT EXISTS quotes (
        id                      INTEGER PRIMARY KEY AUTOINCREMENT,
        numero                  TEXT NOT NULL UNIQUE,
        fecha                   TEXT NOT NULL,
        fecha_vencimiento       TEXT NOT NULL,
        cliente_id              INTEGER REFERENCES clientes(id),
        cliente_nombre          TEXT NOT NULL,
        cliente_doc             TEXT DEFAULT '',
        cliente_tel             TEXT DEFAULT '',
        cliente_dir             TEXT DEFAULT '',
        cliente_correo          TEXT DEFAULT '',
        subtotal                REAL NOT NULL DEFAULT 0,
        descuento_valor         REAL NOT NULL DEFAULT 0,
        descuento_pct           REAL NOT NULL DEFAULT 0,
        impuesto_valor          REAL NOT NULL DEFAULT 0,
        total                   REAL NOT NULL DEFAULT 0,
        estado                  TEXT NOT NULL DEFAULT 'Pendiente',
        observaciones           TEXT DEFAULT '',
        condiciones_comerciales TEXT DEFAULT '',
        factura_id              INTEGER,
        usuario                 TEXT DEFAULT '',
        creado                  TEXT NOT NULL,
        actualizado             TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_quotes_fecha ON quotes(fecha)",
    "CREATE INDEX IF NOT EXISTS idx_quotes_estado ON quotes(estado)",
    """CREATE TABLE IF NOT EXISTS quote_items (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        cotizacion_id   INTEGER NOT NULL REFERENCES quotes(id) ON DELETE CASCADE,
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
        pagos_resumen     TEXT DEFAULT '',
        estado            TEXT DEFAULT 'Pagada',
        estado_dian       TEXT DEFAULT 'Pendiente de emision',
        cotizacion_id     INTEGER REFERENCES quotes(id),
        fecha_vencimiento TEXT DEFAULT '',
        saldo_pendiente   REAL NOT NULL DEFAULT 0,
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
        tipo              TEXT NOT NULL DEFAULT 'Compra',
        fecha             TEXT NOT NULL,
        fecha_recepcion   TEXT DEFAULT '',
        proveedor_id      INTEGER REFERENCES proveedores(id),
        proveedor_nombre  TEXT DEFAULT '',
        factura_proveedor TEXT DEFAULT '',
        subtotal          REAL NOT NULL DEFAULT 0,
        impuesto_valor    REAL NOT NULL DEFAULT 0,
        total             REAL NOT NULL DEFAULT 0,
        forma_pago        TEXT DEFAULT 'Efectivo',
        dias_credito      INTEGER NOT NULL DEFAULT 0,
        saldo_pendiente   REAL NOT NULL DEFAULT 0,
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
    """CREATE TABLE IF NOT EXISTS gastos (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha          TEXT NOT NULL,
        concepto       TEXT NOT NULL,
        categoria      TEXT DEFAULT 'General',
        valor          REAL NOT NULL DEFAULT 0,
        forma_pago     TEXT DEFAULT 'Efectivo',
        sesion_caja_id INTEGER,
        observaciones  TEXT DEFAULT '',
        usuario        TEXT DEFAULT '',
        creado         TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS cash_sessions (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha_apertura    TEXT NOT NULL,
        fecha_cierre      TEXT DEFAULT '',
        usuario_apertura  TEXT NOT NULL,
        usuario_cierre    TEXT DEFAULT '',
        base_inicial      REAL NOT NULL DEFAULT 0,
        ingresos_efectivo REAL NOT NULL DEFAULT 0,
        ingresos_otros    REAL NOT NULL DEFAULT 0,
        egresos_efectivo  REAL NOT NULL DEFAULT 0,
        retiros           REAL NOT NULL DEFAULT 0,
        efectivo_esperado REAL NOT NULL DEFAULT 0,
        efectivo_contado  REAL NOT NULL DEFAULT 0,
        diferencia        REAL NOT NULL DEFAULT 0,
        estado            TEXT NOT NULL DEFAULT 'Abierta',
        observaciones     TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS cash_movements (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        sesion_id  INTEGER NOT NULL REFERENCES cash_sessions(id) ON DELETE CASCADE,
        fecha      TEXT NOT NULL,
        tipo       TEXT NOT NULL,
        medio_pago TEXT NOT NULL DEFAULT 'Efectivo',
        concepto   TEXT NOT NULL,
        valor      REAL NOT NULL DEFAULT 0,
        origen     TEXT DEFAULT '',
        origen_id  INTEGER,
        usuario    TEXT DEFAULT '',
        observacion TEXT DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_cash_mov_sesion ON cash_movements(sesion_id)",
    """CREATE TABLE IF NOT EXISTS payments (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha          TEXT NOT NULL,
        origen         TEXT NOT NULL,
        origen_id      INTEGER NOT NULL,
        medio_pago     TEXT NOT NULL,
        valor          REAL NOT NULL DEFAULT 0,
        referencia     TEXT DEFAULT '',
        sesion_caja_id INTEGER,
        usuario        TEXT DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_payments_origen ON payments(origen, origen_id)",
    """CREATE TABLE IF NOT EXISTS accounts_receivable (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        factura_id        INTEGER UNIQUE REFERENCES facturas(id) ON DELETE CASCADE,
        cliente_id        INTEGER REFERENCES clientes(id),
        cliente_nombre    TEXT NOT NULL,
        numero_documento  TEXT NOT NULL,
        fecha_emision     TEXT NOT NULL,
        fecha_vencimiento TEXT NOT NULL,
        valor_original    REAL NOT NULL DEFAULT 0,
        saldo_pendiente   REAL NOT NULL DEFAULT 0,
        estado            TEXT NOT NULL DEFAULT 'Pendiente',
        observaciones     TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS receivable_payments (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        cuenta_id      INTEGER NOT NULL REFERENCES accounts_receivable(id) ON DELETE CASCADE,
        recibo_numero  TEXT NOT NULL,
        fecha          TEXT NOT NULL,
        medio_pago     TEXT NOT NULL DEFAULT 'Efectivo',
        valor          REAL NOT NULL DEFAULT 0,
        sesion_caja_id INTEGER,
        usuario        TEXT DEFAULT '',
        observacion    TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS accounts_payable (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        compra_id         INTEGER REFERENCES compras(id) ON DELETE SET NULL,
        proveedor_id      INTEGER REFERENCES proveedores(id),
        proveedor_nombre  TEXT NOT NULL,
        numero_documento  TEXT NOT NULL,
        fecha_emision     TEXT NOT NULL,
        fecha_vencimiento TEXT NOT NULL,
        valor_original    REAL NOT NULL DEFAULT 0,
        saldo_pendiente   REAL NOT NULL DEFAULT 0,
        estado            TEXT NOT NULL DEFAULT 'Pendiente',
        observaciones     TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS payable_payments (
        id                 INTEGER PRIMARY KEY AUTOINCREMENT,
        cuenta_id          INTEGER NOT NULL REFERENCES accounts_payable(id) ON DELETE CASCADE,
        comprobante_numero TEXT NOT NULL,
        fecha              TEXT NOT NULL,
        medio_pago         TEXT NOT NULL DEFAULT 'Efectivo',
        valor              REAL NOT NULL DEFAULT 0,
        sesion_caja_id     INTEGER,
        usuario            TEXT DEFAULT '',
        observacion        TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS electronic_documents (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        venta_id          INTEGER NOT NULL UNIQUE REFERENCES facturas(id) ON DELETE CASCADE,
        tipo_documento    TEXT NOT NULL DEFAULT 'Factura Electronica de Venta',
        prefijo           TEXT NOT NULL DEFAULT 'FE',
        numero_documento  TEXT NOT NULL,
        fecha_expedicion  TEXT NOT NULL,
        cufe              TEXT DEFAULT '',
        estado_validacion TEXT NOT NULL DEFAULT 'Pendiente de emision',
        fecha_validacion  TEXT DEFAULT '',
        ruta_pdf          TEXT DEFAULT '',
        ruta_xml          TEXT DEFAULT '',
        observaciones     TEXT DEFAULT '',
        usuario           TEXT DEFAULT '',
        creado            TEXT NOT NULL,
        actualizado       TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS document_events (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        documento_id INTEGER NOT NULL REFERENCES electronic_documents(id) ON DELETE CASCADE,
        fecha        TEXT NOT NULL,
        estado       TEXT NOT NULL,
        detalle      TEXT DEFAULT '',
        usuario      TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS sales_returns (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        numero          TEXT NOT NULL UNIQUE,
        factura_id      INTEGER NOT NULL REFERENCES facturas(id),
        factura_numero  TEXT NOT NULL,
        fecha           TEXT NOT NULL,
        motivo          TEXT DEFAULT '',
        subtotal        REAL NOT NULL DEFAULT 0,
        impuesto_valor  REAL NOT NULL DEFAULT 0,
        total           REAL NOT NULL DEFAULT 0,
        reintegrar_caja INTEGER NOT NULL DEFAULT 1,
        usuario         TEXT DEFAULT '',
        creado          TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS sales_return_items (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        devolucion_id   INTEGER NOT NULL REFERENCES sales_returns(id) ON DELETE CASCADE,
        producto_id     INTEGER NOT NULL REFERENCES productos(id),
        codigo_barras   TEXT DEFAULT '',
        descripcion     TEXT NOT NULL,
        cantidad        REAL NOT NULL,
        precio_unitario REAL NOT NULL,
        impuesto_tarifa REAL NOT NULL DEFAULT 0,
        total           REAL NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS role_permissions (
        perfil    TEXT NOT NULL,
        permiso   TEXT NOT NULL,
        permitido INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (perfil, permiso))""",
    """CREATE TABLE IF NOT EXISTS backups (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha             TEXT NOT NULL,
        archivo           TEXT NOT NULL,
        ruta              TEXT NOT NULL,
        tamano_bytes      INTEGER NOT NULL DEFAULT 0,
        integridad_ok     INTEGER NOT NULL DEFAULT 1,
        tipo              TEXT NOT NULL DEFAULT 'Manual',
        ubicacion_externa TEXT DEFAULT '',
        usuario           TEXT DEFAULT '')""",
]


# Codigos del catalogo de ejemplo con el que se prueba el sistema.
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
    Agrega columnas nuevas a bases ya existentes de forma idempotente.
    """
    pendientes = (
        ("productos", "es_demo",
         "ALTER TABLE productos ADD COLUMN es_demo INTEGER NOT NULL DEFAULT 0"),
        ("productos", "stock_maximo",
         "ALTER TABLE productos ADD COLUMN stock_maximo REAL NOT NULL DEFAULT 0"),
        ("productos", "impuesto_id",
         "ALTER TABLE productos ADD COLUMN impuesto_id INTEGER"),
        ("clientes", "tipo_identificacion",
         "ALTER TABLE clientes ADD COLUMN tipo_identificacion TEXT DEFAULT 'CC'"),
        ("clientes", "responsabilidades",
         "ALTER TABLE clientes ADD COLUMN responsabilidades TEXT DEFAULT ''"),
        ("clientes", "estado",
         "ALTER TABLE clientes ADD COLUMN estado TEXT DEFAULT 'Activo'"),
        ("proveedores", "tipo_identificacion",
         "ALTER TABLE proveedores ADD COLUMN tipo_identificacion TEXT DEFAULT 'NIT'"),
        ("proveedores", "regimen",
         "ALTER TABLE proveedores ADD COLUMN regimen TEXT DEFAULT ''"),
        ("proveedores", "condiciones_pago",
         "ALTER TABLE proveedores ADD COLUMN condiciones_pago TEXT DEFAULT 'Contado'"),
        ("proveedores", "dias_credito",
         "ALTER TABLE proveedores ADD COLUMN dias_credito INTEGER DEFAULT 0"),
        ("facturas", "pagos_resumen",
         "ALTER TABLE facturas ADD COLUMN pagos_resumen TEXT DEFAULT ''"),
        ("facturas", "estado_dian",
         "ALTER TABLE facturas ADD COLUMN estado_dian TEXT DEFAULT 'Pendiente de emision'"),
        ("facturas", "cotizacion_id",
         "ALTER TABLE facturas ADD COLUMN cotizacion_id INTEGER"),
        ("facturas", "fecha_vencimiento",
         "ALTER TABLE facturas ADD COLUMN fecha_vencimiento TEXT DEFAULT ''"),
        ("facturas", "saldo_pendiente",
         "ALTER TABLE facturas ADD COLUMN saldo_pendiente REAL NOT NULL DEFAULT 0"),
        ("compras", "tipo",
         "ALTER TABLE compras ADD COLUMN tipo TEXT NOT NULL DEFAULT 'Compra'"),
        ("compras", "fecha_recepcion",
         "ALTER TABLE compras ADD COLUMN fecha_recepcion TEXT DEFAULT ''"),
        ("compras", "dias_credito",
         "ALTER TABLE compras ADD COLUMN dias_credito INTEGER NOT NULL DEFAULT 0"),
        ("compras", "saldo_pendiente",
         "ALTER TABLE compras ADD COLUMN saldo_pendiente REAL NOT NULL DEFAULT 0"),
        ("gastos", "sesion_caja_id",
         "ALTER TABLE gastos ADD COLUMN sesion_caja_id INTEGER"),
        ("gastos", "observaciones",
         "ALTER TABLE gastos ADD COLUMN observaciones TEXT DEFAULT ''"),
    )
    for tabla, columna, sentencia in pendientes:
        cols = _columnas(conexion, tabla)
        if cols and columna not in cols:
            conexion.cnx.execute(sentencia)
    conexion.cnx.commit()


def sembrar_catalogos_base(conexion) -> None:
    """Crea impuestos, listas de precios y permisos base si no existen."""
    impuestos = [
        ("IVA19", "IVA General 19%", 19.0, "IVA"),
        ("IVA5", "IVA Reducido 5%", 5.0, "IVA"),
        ("EXENTO", "Exento / Excluido 0%", 0.0, "IVA"),
        ("INC8", "Impuesto Nacional al Consumo 8%", 8.0, "INC"),
    ]
    for codigo, nombre, tarifa, tipo in impuestos:
        conexion.cnx.execute(
            "INSERT OR IGNORE INTO taxes(codigo, nombre, tarifa, tipo, activo) "
            "VALUES(?,?,?,?,1)",
            (codigo, nombre, tarifa, tipo),
        )

    listas = [
        ("General", "Lista de precios al publico general", 0.0),
        ("Mayorista", "Lista preferencial para mayoristas", 10.0),
    ]
    for nombre, desc, dto in listas:
        conexion.cnx.execute(
            "INSERT OR IGNORE INTO price_lists(nombre, descripcion, descuento_pct, activa) "
            "VALUES(?,?,?,1)",
            (nombre, desc, dto),
        )

    permisos_base = {
        "administrador": {
            "descuentos": 1, "stock_negativo": 1, "anular_factura": 1,
            "configuracion": 1, "caja": 1, "dian": 1,
            "ajustar_inventario": 1, "devoluciones": 1, "editar_precios": 1,
        },
        "vendedor": {
            "descuentos": 1, "stock_negativo": 0, "anular_factura": 0,
            "configuracion": 0, "caja": 1, "dian": 1,
            "ajustar_inventario": 0, "devoluciones": 0, "editar_precios": 0,
        },
        "almacenista": {
            "descuentos": 0, "stock_negativo": 0, "anular_factura": 0,
            "configuracion": 0, "caja": 0, "dian": 0,
            "ajustar_inventario": 1, "devoluciones": 0, "editar_precios": 1,
        },
    }
    for perfil, mapa in permisos_base.items():
        for permiso, permitido in mapa.items():
            conexion.cnx.execute(
                "INSERT OR IGNORE INTO role_permissions(perfil, permiso, permitido) "
                "VALUES(?,?,?)",
                (perfil, permiso, permitido),
            )
    conexion.cnx.commit()


def _columnas(conexion, tabla: str) -> list:
    filas = conexion.cnx.execute("PRAGMA table_info(" + tabla + ")").fetchall()
    return [f[1] for f in filas]


def marcar_catalogo_demo(conexion, codigos=CODIGOS_DEMO) -> int:
    """
    Marca como demostracion los productos cuyo codigo esta en la lista.
    """
    total = 0
    for codigo in codigos:
        cursor = conexion.cnx.execute(
            "UPDATE productos SET es_demo=1 WHERE codigo_barras=? "
            "AND COALESCE(es_demo, 0) = 0", (codigo,))
        total += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
    conexion.cnx.commit()
    return total
