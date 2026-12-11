# -*- coding: utf-8 -*-
"""
Capa de negocio. Aqui viven todas las reglas automaticas del sistema:
movimientos de inventario, facturacion, compras, reportes y seguridad.
La interfaz grafica solo llama a estos servicios.
"""
from __future__ import annotations

import hashlib
import os
import platform
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

from config import CONFIG
from database import BD


# ============================================================== EXCEPCIONES
class ErrorSistema(Exception):
    """Error de negocio que se muestra al usuario en un cuadro de dialogo."""


class ErrorStock(ErrorSistema):
    pass


class ErrorDatos(ErrorSistema):
    pass


# ============================================================== UTILIDADES
def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hoy() -> str:
    return date.today().strftime("%Y-%m-%d")


def fecha_legible(valor: str) -> str:
    """Convierte 2026-12-05 14:33:00 en 05/12/2026 14:33."""
    if not valor:
        return ""
    try:
        dt = datetime.strptime(valor[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        try:
            dt = datetime.strptime(valor[:10], "%Y-%m-%d")
        except ValueError:
            return valor
    if len(valor) > 10:
        return dt.strftime("%d/%m/%Y %H:%M")
    return dt.strftime("%d/%m/%Y")


def redondear(valor: float, decimales: int = 2) -> float:
    return round(float(valor or 0) + 1e-9, decimales)


def hash_clave(clave: str) -> str:
    from infraestructura.persistencia.repositorio_usuarios import cifrar_clave
    return cifrar_clave(clave)


# ================================================================ SEGURIDAD
PERFILES = {
    "administrador": {
        "etiqueta": "Administrador",
        "modulos": ["panel", "cotizaciones", "facturacion", "entrada", "inventario",
                    "facturas", "compras", "clientes", "proveedores", "caja",
                    "dian", "cartera_cxc", "cartera_cxp", "reportes", "usuarios",
                    "historial", "respaldo", "configuracion"],
    },
    "vendedor": {
        "etiqueta": "Vendedor",
        "modulos": ["panel", "cotizaciones", "facturacion", "inventario",
                    "facturas", "clientes", "caja", "dian", "cartera_cxc", "reportes"],
    },
    "almacenista": {
        "etiqueta": "Almacenista",
        "modulos": ["panel", "entrada", "inventario", "compras", "proveedores",
                    "cartera_cxp", "reportes", "historial"],
    },
}


class Seguridad:
    """Autenticacion, perfiles y bitacora de operaciones."""

    def __init__(self, base=BD):
        self.bd = base

    def crear_admin_inicial(self) -> None:
        if self.bd.escalar("SELECT COUNT(*) FROM usuarios", (), 0) == 0:
            self.bd.ejecutar(
                "INSERT INTO usuarios(usuario, clave_hash, nombre, perfil, activo, creado) "
                "VALUES(?,?,?,?,1,?)",
                ("admin", hash_clave("admin123"), "Administrador del sistema",
                 "administrador", ahora()),
            )
        if self.bd.escalar("SELECT COUNT(*) FROM productos", (), 0) == 0:
            self._cargar_demo()

    def autenticar(self, usuario: str, clave: str) -> Optional[dict]:
        from infraestructura.persistencia.repositorio_usuarios import verificar_clave
        fila = self.bd.uno(
            "SELECT * FROM usuarios WHERE usuario=? AND activo=1", (usuario.strip(),))
        if not fila:
            return None
        if not verificar_clave(clave, fila["clave_hash"]):
            return None
        if not str(fila["clave_hash"]).startswith("pbkdf2_sha256$"):
            self.bd.ejecutar("UPDATE usuarios SET clave_hash=? WHERE id=?",
                             (hash_clave(clave), fila["id"]))
        return fila

    def tiene_permiso(self, perfil: str, permiso: str) -> bool:
        if perfil == "administrador":
            return True
        fila = self.bd.uno(
            "SELECT permitido FROM role_permissions WHERE perfil=? AND permiso=?",
            (perfil, permiso))
        return bool(fila["permitido"]) if fila else False

    def listar_permisos(self) -> list:
        return self.bd.todos(
            "SELECT perfil, permiso, permitido FROM role_permissions ORDER BY perfil, permiso")

    def guardar_permiso(self, perfil: str, permiso: str, permitido: bool) -> None:
        self.bd.ejecutar(
            "INSERT INTO role_permissions(perfil, permiso, permitido) VALUES(?,?,?) "
            "ON CONFLICT(perfil, permiso) DO UPDATE SET permitido=excluded.permitido",
            (perfil, permiso, 1 if permitido else 0))

    def listar_usuarios(self) -> list:
        return self.bd.todos("SELECT * FROM usuarios ORDER BY nombre")

    def guardar_usuario(self, datos: dict, usuario_id: Optional[int] = None) -> int:
        if not datos.get("usuario"):
            raise ErrorDatos("El nombre de usuario es obligatorio.")
        if not datos.get("nombre"):
            raise ErrorDatos("El nombre completo es obligatorio.")
        if usuario_id:
            self.bd.ejecutar(
                "UPDATE usuarios SET usuario=?, nombre=?, perfil=?, activo=? WHERE id=?",
                (datos["usuario"], datos["nombre"], datos.get("perfil", "vendedor"),
                 1 if datos.get("activo", True) else 0, usuario_id),
            )
            if datos.get("clave"):
                self.bd.ejecutar("UPDATE usuarios SET clave_hash=? WHERE id=?",
                                 (hash_clave(datos["clave"]), usuario_id))
            return usuario_id
        if not datos.get("clave"):
            raise ErrorDatos("Debe asignar una contrasena al usuario nuevo.")
        try:
            cur = self.bd.ejecutar(
                "INSERT INTO usuarios(usuario, clave_hash, nombre, perfil, activo, creado) "
                "VALUES(?,?,?,?,?,?)",
                (datos["usuario"], hash_clave(datos["clave"]), datos["nombre"],
                 datos.get("perfil", "vendedor"), 1 if datos.get("activo", True) else 0,
                 ahora()),
            )
        except Exception as exc:  # noqa: BLE001
            raise ErrorDatos(f"No se pudo crear el usuario: {exc}") from exc
        return cur.lastrowid

    def eliminar_usuario(self, usuario_id: int) -> None:
        total = self.bd.escalar(
            "SELECT COUNT(*) FROM usuarios WHERE perfil='administrador' AND activo=1", (), 0)
        fila = self.bd.uno("SELECT * FROM usuarios WHERE id=?", (usuario_id,))
        if fila and fila["perfil"] == "administrador" and total <= 1:
            raise ErrorDatos("Debe existir al menos un administrador activo.")
        self.bd.ejecutar("DELETE FROM usuarios WHERE id=?", (usuario_id,))

    def registrar(self, usuario: str, accion: str, modulo: str, detalle: str = "") -> None:
        self.bd.ejecutar(
            "INSERT INTO historial(fecha, usuario, accion, modulo, detalle, equipo) "
            "VALUES(?,?,?,?,?,?)",
            (ahora(), usuario or "sistema", accion, modulo, detalle,
             platform.node() or "local"),
        )

    def historial(self, limite: int = 500, filtro: str = "") -> list:
        sql = "SELECT * FROM historial WHERE 1=1"
        params: list = []
        if filtro:
            sql += " AND (accion LIKE ? OR modulo LIKE ? OR usuario LIKE ? OR detalle LIKE ?)"
            params += [f"%{filtro}%"] * 4
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)

    # -------------------------------------------------------------- demo
    def _cargar_demo(self) -> None:
        """Catalogo minimo de arranque, para que el sistema nunca este vacio."""
        ejemplos = [
            ("7702001000011", "Aire acondicionado split 12.000 BTU inverter",
             "Equipo de aire acondicionado tipo split, 12000 BTU, tecnologia inverter, "
             "gas R410a, 110V.", "Aires acondicionados", "Samsung", "AR12TQHZ", 1350000,
             1990000, 3, 2),
            ("7702001000028", "Aire acondicionado split 18.000 BTU",
             "Equipo split 18000 BTU, 220V, control remoto incluido.",
             "Aires acondicionados", "LG", "S18EQ", 1980000, 2790000, 2, 2),
            ("7702002000010", "Unidad condensadora para refrigeracion 1 HP",
             "Condensadora de 1 HP para cuarto frio, refrigerante R404a.",
             "Refrigeracion", "Bohn", "CD-1HP", 1750000, 2450000, 2, 1),
            ("7702002000027", "Evaporador de techo 2.000 BTU",
             "Evaporador para cuarto frio, aletas de aluminio.",
             "Refrigeracion", "Bohn", "EV-2000", 640000, 950000, 4, 2),
            ("7702003000019", "Gas refrigerante R410a x 800 g",
             "Cilindro de gas refrigerante R410a, presentacion 800 gramos.",
             "Refrigerantes", "Dupont", "R410A-800", 42000, 69000, 25, 6),
            ("7702003000026", "Gas refrigerante R134a x 1 kg",
             "Cilindro de gas refrigerante R134a, presentacion 1 kilogramo.",
             "Refrigerantes", "Dupont", "R134A-1K", 58000, 92000, 18, 6),
            ("7702004000018", "Capacitor de arranque 35/5 MFD",
             "Capacitor dual 35/5 microfaradios para motocompresor.",
             "Repuestos", "Tecumseh", "CAP-355", 38000, 62000, 30, 8),
            ("7702004000025", "Contactor bipolar 30 A",
             "Contactor 2 polos 30 amperios 24V para equipos de refrigeracion.",
             "Repuestos", "Schneider", "LC1D30", 95000, 148000, 14, 5),
            ("7702004000032", "Presostato de alta y baja",
             "Presostato combinado de alta y baja presion, conexion 1/4.",
             "Repuestos", "Danfoss", "KP15", 132000, 198000, 9, 4),
            ("7702005000017", "Manometro multiple 4 vias",
             "Juego de manometros con mangueras para carga de refrigerante.",
             "Herramientas", "Robinair", "MG-4V", 320000, 465000, 6, 3),
            ("7702005000024", "Bomba de vacio 5 CFM",
             "Bomba de vacio de 5 CFM, monofasica 110V.",
             "Herramientas", "Value", "BV-5CFM", 680000, 940000, 4, 2),
            ("7702005000031", "Detector de fugas electronico",
             "Detector electronico de fugas de refrigerante con alarma sonora.",
             "Herramientas", "Testo", "DF-316", 460000, 690000, 3, 2),
            ("7702006000016", "Tuberia de cobre 1/4 pulgada x 15 m",
             "Rollo de tuberia de cobre flexible de 1/4 pulgada, 15 metros.",
             "Accesorios", "Cobrecol", "TC-14-15", 240000, 335000, 10, 4),
            ("7702006000023", "Cinta aislante para refrigeracion",
             "Rollo de cinta aislante blanca de 19 mm, resistencia termica.",
             "Accesorios", "3M", "CI-19", 12000, 21000, 40, 12),
            ("7702007000015", "Candado de seguridad 50 mm",
             "Candado de acero con arco protegido de 50 mm.",
             "Ferreteria", "Yale", "CD-50", 26000, 42000, 20, 6),
            ("7702007000022", "Juego de llaves mixtas 12 piezas",
             "Set de llaves mixtas 8-19 mm en acero cromo vanadio.",
             "Ferreteria", "Stanley", "LM-12", 148000, 225000, 7, 3),
            ("7702007000039", "Silicona transparente 300 ml",
             "Cartucho de silicona transparente multiproposito 300 ml.",
             "Ferreteria", "Loctite", "SI-300", 14500, 26500, 35, 10),
        ]
        # Proveedores y clientes de ejemplo
        prov = self.bd.ejecutar(
            "INSERT INTO proveedores(identificacion, nombre, contacto, telefono, "
            "direccion, correo, ciudad, notas, creado) VALUES(?,?,?,?,?,?,?,?,?)",
            ("900.555.111-2", "Distribuidora Termica del Norte S.A.S.", "Carlos Mendoza",
             "(605) 388 1122", "Zona Industrial Via 40 No. 72-15", "compras@termicanorte.co",
             "Barranquilla", "Proveedor principal de equipos y repuestos", ahora()),
        )
        proveedor_id = prov.lastrowid
        self.bd.ejecutar(
            "INSERT INTO proveedores(identificacion, nombre, contacto, telefono, "
            "direccion, correo, ciudad, notas, creado) VALUES(?,?,?,?,?,?,?,?,?)",
            ("900.777.333-9", "Importadora Ferretera Andina Ltda.", "Marta Rios",
             "(601) 744 9080", "Calle 13 No. 68-40", "ventas@ferreteraandina.co",
             "Bogota", "Herramientas y ferreteria", ahora()),
        )
        self.bd.ejecutar(
            "INSERT INTO clientes(identificacion, nombre, telefono, direccion, correo, "
            "ciudad, tipo, cupo_credito, notas, creado) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("", "Consumidor final", "", "", "", "", "Cliente", 0, "", ahora()),
        )
        self.bd.ejecutar(
            "INSERT INTO clientes(identificacion, nombre, telefono, direccion, correo, "
            "ciudad, tipo, cupo_credito, notas, creado) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("72.145.889", "Luis Alberto Camargo", "300 555 1122",
             "Carrera 45 No. 82-14", "luis.camargo@gmail.com", "Barranquilla",
             "Cliente", 2000000, "Cliente frecuente", ahora()),
        )
        self.bd.ejecutar(
            "INSERT INTO clientes(identificacion, nombre, telefono, direccion, correo, "
            "ciudad, tipo, cupo_credito, notas, creado) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("900.222.444-1", "Hotel Costa Azul S.A.S.", "(605) 311 7788",
             "Via al Mar No. 5-90", "mantenimiento@costaazul.co", "Puerto Colombia",
             "Empresa", 5000000, "Mantenimiento de 40 habitaciones", ahora()),
        )

        for (barras, nombre, descripcion, categoria, marca, referencia, costo, precio,
             stock, minimo) in ejemplos:
            cur = self.bd.ejecutar(
                "INSERT INTO productos(codigo_barras, nombre, descripcion, categoria, "
                "marca, referencia, unidad, costo, precio_venta, impuesto_tarifa, stock, "
                "stock_minimo, ubicacion, proveedor_id, activo, creado) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
                (barras, nombre, descripcion, categoria, marca, referencia, "Unidad",
                 costo, precio, CONFIG.tarifa_impuesto, stock, minimo,
                 f"B{minimo}-{categoria[:2].upper()}", proveedor_id, ahora()),
            )
            self.bd.ejecutar(
                "INSERT INTO movimientos(fecha, producto_id, tipo, cantidad, saldo, "
                "costo_unitario, referencia, origen, usuario, observacion) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (ahora(), cur.lastrowid, "INICIAL", stock, stock, costo,
                 "Carga inicial de catalogo", "INVENTARIO", "sistema",
                 "Existencias iniciales del sistema"),
            )


# =============================================================== INVENTARIO
class Inventario:
    """Productos, existencias y movimientos. El stock se mueve con movimientos."""

    def __init__(self, base=BD):
        self.bd = base

    # ------------------------------------------------------------ consulta
    def buscar_por_codigo(self, codigo: str) -> Optional[dict]:
        codigo = (codigo or "").strip()
        if not codigo:
            return None
        fila = self.bd.uno("SELECT * FROM productos WHERE codigo_barras=?", (codigo,))
        if fila:
            return fila
        return self.bd.uno("SELECT * FROM productos WHERE codigo_interno=?", (codigo,))

    def obtener(self, producto_id: int) -> Optional[dict]:
        return self.bd.uno("SELECT * FROM productos WHERE id=?", (producto_id,))

    def listar(self, filtro: str = "", categoria: str = "", solo_activos: bool = True,
               orden: str = "nombre") -> list:
        sql = "SELECT * FROM productos WHERE 1=1"
        params: list = []
        if solo_activos:
            sql += " AND activo=1"
        if filtro:
            sql += (" AND (nombre LIKE ? OR codigo_barras LIKE ? OR codigo_interno LIKE ? "
                    "OR referencia LIKE ? OR marca LIKE ? OR descripcion LIKE ?)")
            params += [f"%{filtro}%"] * 6
        if categoria and categoria != "Todas":
            sql += " AND categoria=?"
            params.append(categoria)
        columnas = {"nombre": "nombre", "barras": "codigo_barras", "marca": "marca",
                    "categoria": "categoria", "stock": "stock", "precio": "precio_venta"}
        sql += f" ORDER BY {columnas.get(orden, 'nombre')} COLLATE NOCASE"
        return self.bd.todos(sql, params)

    def categorias(self) -> list:
        filas = self.bd.todos(
            "SELECT DISTINCT categoria FROM productos WHERE categoria<>'' "
            "ORDER BY categoria COLLATE NOCASE")
        return [f["categoria"] for f in filas]

    def marcas(self) -> list:
        filas = self.bd.todos(
            "SELECT DISTINCT marca FROM productos WHERE marca<>'' "
            "ORDER BY marca COLLATE NOCASE")
        return [f["marca"] for f in filas]

    def stock_bajo(self) -> list:
        return self.bd.todos(
            "SELECT p.*, pr.nombre AS proveedor FROM productos p "
            "LEFT JOIN proveedores pr ON pr.id = p.proveedor_id "
            "WHERE p.activo=1 AND p.stock>0 AND p.stock<=p.stock_minimo "
            "ORDER BY p.stock ASC")

    def agotados(self) -> list:
        return self.bd.todos(
            "SELECT * FROM productos WHERE activo=1 AND stock<=0 ORDER BY nombre COLLATE NOCASE")

    def productos_sin_movimiento(self, dias: int = 30) -> list:
        limite = (date.today() - timedelta(days=max(1, int(dias)))).strftime("%Y-%m-%d")
        return self.bd.todos("""
            SELECT p.*, MAX(date(m.fecha)) AS ultimo_movimiento
            FROM productos p
            LEFT JOIN movimientos m ON m.producto_id = p.id
            WHERE p.activo=1
            GROUP BY p.id
            HAVING ultimo_movimiento IS NULL OR date(ultimo_movimiento) < date(?)
            ORDER BY ultimo_movimiento ASC, p.nombre COLLATE NOCASE""", (limite,))

    def productos_margen_negativo(self) -> list:
        return self.bd.todos("""
            SELECT * FROM productos
            WHERE activo=1 AND (precio_venta <= 0 OR precio_venta < costo)
            ORDER BY (precio_venta - costo) ASC""")

    def listar_impuestos(self) -> list:
        return self.bd.todos("SELECT * FROM taxes WHERE activo=1 ORDER BY tarifa DESC")

    def listar_listas_precios(self) -> list:
        return self.bd.todos("SELECT * FROM price_lists WHERE activa=1 ORDER BY id")

    def precios_producto(self, producto_id: int) -> list:
        return self.bd.todos("""
            SELECT pl.id AS lista_id, pl.nombre, pl.descuento_pct,
                   COALESCE(pp.precio, 0) AS precio
            FROM price_lists pl
            LEFT JOIN product_prices pp ON pp.lista_id = pl.id AND pp.producto_id=?
            WHERE pl.activa=1 ORDER BY pl.id""", (producto_id,))

    def guardar_precio_lista(self, producto_id: int, lista_id: int, precio: float) -> None:
        self.bd.ejecutar(
            "INSERT INTO product_prices(producto_id, lista_id, precio) VALUES(?,?,?) "
            "ON CONFLICT(producto_id, lista_id) DO UPDATE SET precio=excluded.precio",
            (producto_id, lista_id, float(precio or 0)))

    def precio_en_lista(self, producto: dict, lista_id: Optional[int]) -> float:
        base = float(producto.get("precio_venta") or 0)
        if not lista_id:
            return base
        fila = self.bd.uno(
            "SELECT precio FROM product_prices WHERE producto_id=? AND lista_id=?",
            (producto["id"], lista_id))
        if fila and float(fila["precio"] or 0) > 0:
            return float(fila["precio"])
        lista = self.bd.uno("SELECT descuento_pct FROM price_lists WHERE id=?", (lista_id,))
        if lista and float(lista["descuento_pct"] or 0) > 0:
            return redondear(base * (1.0 - float(lista["descuento_pct"]) / 100.0))
        return base

    def valor_inventario(self, criterio: str = "costo") -> float:
        columna = "precio_venta" if criterio == "venta" else "costo"
        return float(self.bd.escalar(
            f"SELECT SUM(stock * {columna}) FROM productos WHERE activo=1", (), 0.0))

    def total_productos(self) -> int:
        return int(self.bd.escalar("SELECT COUNT(*) FROM productos WHERE activo=1", (), 0))

    def total_unidades(self) -> float:
        return float(self.bd.escalar(
            "SELECT SUM(stock) FROM productos WHERE activo=1", (), 0.0))

    def movimientos(self, producto_id: Optional[int] = None, limite: int = 300,
                    tipo: str = "", desde: str = "", hasta: str = "") -> list:
        sql = ("SELECT m.*, p.nombre AS producto, p.codigo_barras FROM movimientos m "
               "JOIN productos p ON p.id = m.producto_id WHERE 1=1")
        params: list = []
        if producto_id:
            sql += " AND m.producto_id=?"
            params.append(producto_id)
        if tipo and tipo != "Todos":
            sql += " AND m.tipo=?"
            params.append(tipo)
        if desde:
            sql += " AND date(m.fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(m.fecha) <= date(?)"
            params.append(hasta)
        sql += " ORDER BY m.id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)

    # ------------------------------------------------------------- escritura
    def _aplicar_movimiento(self, producto_id: int, tipo: str, cantidad: float,
                            costo_unitario: float, referencia: str, origen: str,
                            origen_id: Optional[int], usuario: str,
                            observacion: str, permitir_negativo: bool = False,
                            fecha: Optional[str] = None) -> float:
        """Ajusta el stock y deja el registro en el historial de movimientos."""
        producto = self.obtener(producto_id)
        if not producto:
            raise ErrorDatos("El producto indicado no existe.")
        cantidad = float(cantidad or 0)
        if cantidad == 0:
            raise ErrorDatos("La cantidad debe ser distinta de cero.")
        nuevo = float(producto["stock"]) + cantidad
        if nuevo < 0 and not permitir_negativo:
            raise ErrorStock(
                f"Existencias insuficientes de '{producto['nombre']}'.\n"
                f"Disponible: {CONFIG.formatear_numero(producto['stock'], 2)} "
                f"{producto['unidad']} - solicitado: {CONFIG.formatear_numero(cantidad, 2)}.")
        self.bd.ejecutar("UPDATE productos SET stock=?, actualizado=? WHERE id=?",
                         (nuevo, ahora(), producto_id))
        self.bd.ejecutar(
            "INSERT INTO movimientos(fecha, producto_id, tipo, cantidad, saldo, "
            "costo_unitario, referencia, origen, origen_id, usuario, observacion) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (fecha or ahora(), producto_id, tipo, cantidad, nuevo, costo_unitario,
             referencia, origen, origen_id, usuario, observacion),
        )
        return nuevo

    def guardar_producto(self, datos: dict, producto_id: Optional[int] = None) -> int:
        nombre = (datos.get("nombre") or "").strip()
        barras = (datos.get("codigo_barras") or "").strip()
        interno = (datos.get("codigo_interno") or "").strip()
        if not nombre:
            raise ErrorDatos("El nombre del producto es obligatorio.")
        if not barras:
            raise ErrorDatos("El codigo de barras es obligatorio y debe ser unico.")
        duplicado = self.bd.uno("SELECT id FROM productos WHERE codigo_barras=?", (barras,))
        if duplicado and duplicado["id"] != producto_id:
            raise ErrorDatos(
                f"El codigo de barras {barras} ya esta asignado a otro producto.")
        if interno:
            dup_int = self.bd.uno(
                "SELECT id FROM productos WHERE codigo_interno=? AND codigo_interno<>''",
                (interno,))
            if dup_int and dup_int["id"] != producto_id:
                raise ErrorDatos(
                    f"El codigo interno '{interno}' ya esta asignado a otro producto.")
        campos = dict(
            codigo_barras=barras,
            codigo_interno=interno,
            nombre=nombre,
            descripcion=datos.get("descripcion", "") or "",
            categoria=datos.get("categoria", "General") or "General",
            marca=datos.get("marca", "") or "",
            referencia=datos.get("referencia", "") or "",
            unidad=datos.get("unidad", "Unidad") or "Unidad",
            costo=float(datos.get("costo", 0) or 0),
            precio_venta=float(datos.get("precio_venta", 0) or 0),
            impuesto_tarifa=float(datos.get("impuesto_tarifa", CONFIG.tarifa_impuesto) or 0),
            impuesto_id=datos.get("impuesto_id"),
            stock_minimo=float(datos.get("stock_minimo", CONFIG.entero("stock_minimo_defecto", 5)) or 0),
            stock_maximo=float(datos.get("stock_maximo", 0) or 0),
            ubicacion=datos.get("ubicacion", "") or "",
            proveedor_id=datos.get("proveedor_id"),
            activo=1 if datos.get("activo", True) else 0,
        )
        usuario = datos.get("usuario") or "sistema"
        if producto_id:
            anterior = self.obtener(producto_id)
            asignaciones = ", ".join(f"{c}=?" for c in campos)
            self.bd.ejecutar(
                f"UPDATE productos SET {asignaciones}, actualizado=? WHERE id=?",
                list(campos.values()) + [ahora(), producto_id])
            if anterior:
                cambios = []
                if abs(float(anterior.get("costo") or 0) - campos["costo"]) > 0.001:
                    cambios.append(
                        f"Costo: {anterior.get('costo')} -> {campos['costo']}")
                if abs(float(anterior.get("precio_venta") or 0) - campos["precio_venta"]) > 0.001:
                    cambios.append(
                        f"Precio: {anterior.get('precio_venta')} -> {campos['precio_venta']}")
                if cambios:
                    Seguridad(self.bd).registrar(
                        usuario, "Cambio de costo/precio", "PRODUCTOS",
                        f"{nombre} ({barras}): " + " | ".join(cambios))
            return producto_id

        stock_inicial = float(datos.get("stock", 0) or 0)
        if stock_inicial < 0 and not CONFIG.booleano("permitir_stock_negativo"):
            raise ErrorDatos("No se permiten existencias iniciales negativas.")
        campos["stock"] = 0
        columnas = ", ".join(campos) + ", creado"
        marcas = ", ".join("?" for _ in campos) + ", ?"
        cur = self.bd.ejecutar(
            f"INSERT INTO productos({columnas}) VALUES({marcas})",
            list(campos.values()) + [ahora()])
        nuevo_id = cur.lastrowid
        if stock_inicial:
            self._aplicar_movimiento(
                nuevo_id, "INICIAL", stock_inicial, campos["costo"],
                "Creacion del producto", "INVENTARIO", nuevo_id,
                usuario,
                "Existencia inicial al crear el producto",
                permitir_negativo=CONFIG.booleano("permitir_stock_negativo"))
        return nuevo_id

    def cambiar_estado_producto(self, producto_id: int, activo: bool, usuario: str) -> None:
        prod = self.obtener(producto_id)
        if not prod:
            raise ErrorDatos("El producto no existe.")
        self.bd.ejecutar(
            "UPDATE productos SET activo=?, actualizado=? WHERE id=?",
            (1 if activo else 0, ahora(), producto_id))
        Seguridad(self.bd).registrar(
            usuario,
            "Activacion de producto" if activo else "Desactivacion de producto",
            "PRODUCTOS", f"{prod['nombre']} ({prod['codigo_barras']})")

    def registrar_movimiento_manual(self, producto_id: int, tipo: str, cantidad: float,
                                    usuario: str, referencia: str = "",
                                    observacion: str = "") -> float:
        """Registra movimientos tipificados del Kardex (consumo, traslado, devolucion, ajuste)."""
        producto = self.obtener(producto_id)
        if not producto:
            raise ErrorDatos("El producto indicado no existe.")
        cantidad = abs(float(cantidad or 0))
        if cantidad <= 0:
            raise ErrorDatos("La cantidad debe ser mayor que cero.")
        tipos_entrada = {"ENTRADA_COMPRA", "ENTRADA", "DEVOLUCION_CLIENTE", "AJUSTE_POSITIVO"}
        tipos_salida = {"SALIDA_VENTA", "SALIDA", "SALIDA_CONSUMO",
                        "DEVOLUCION_PROVEEDOR", "AJUSTE_NEGATIVO"}
        if tipo in tipos_entrada:
            delta = cantidad
        elif tipo in tipos_salida:
            delta = -cantidad
        elif tipo == "TRASLADO":
            # El traslado documenta movimiento interno sin alterar el stock global
            self.bd.ejecutar(
                "INSERT INTO movimientos(fecha, producto_id, tipo, cantidad, saldo, "
                "costo_unitario, referencia, origen, origen_id, usuario, observacion) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ahora(), producto_id, "TRASLADO", cantidad, float(producto["stock"]),
                 float(producto["costo"]), referencia or "Traslado de ubicacion",
                 "INVENTARIO", producto_id, usuario, observacion))
            return float(producto["stock"])
        else:
            raise ErrorDatos(f"Tipo de movimiento no reconocido: {tipo}")
        return self._aplicar_movimiento(
            producto_id, tipo, delta, float(producto["costo"]),
            referencia or tipo, "INVENTARIO", producto_id, usuario, observacion,
            permitir_negativo=CONFIG.booleano("permitir_stock_negativo"))

    def historial_producto(self, producto_id: int) -> list:
        return self.movimientos(producto_id=producto_id, limite=1000)

    def generar_plantilla_productos(self, ruta: str) -> str:
        """Genera una plantilla Excel (.xlsx) o CSV para importacion masiva."""
        columnas = [
            "codigo_barras", "codigo_interno", "nombre", "descripcion",
            "categoria", "marca", "referencia", "unidad", "costo",
            "precio_venta", "impuesto_tarifa", "stock_inicial",
            "stock_minimo", "stock_maximo", "ubicacion",
        ]
        ejemplo = [
            "7709990000011", "INT-001", "Producto de ejemplo", "Descripcion opcional",
            "General", "Marca", "REF-1", "Unidad", 10000, 15000, 19, 10, 3, 50, "A1",
        ]
        if ruta.lower().endswith(".xlsx"):
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "Productos"
            ws.append(columnas)
            ws.append(ejemplo)
            wb.save(ruta)
        else:
            import csv
            with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(columnas)
                w.writerow(ejemplo)
        return ruta

    def importar_productos_archivo(self, ruta: str, usuario: str) -> dict:
        """Importa productos por lotes desde Excel (.xlsx) o CSV."""
        if not os.path.exists(ruta):
            raise ErrorDatos("El archivo seleccionado no existe.")
        filas = []
        if ruta.lower().endswith(".xlsx"):
            from openpyxl import load_workbook
            wb = load_workbook(ruta, read_only=True, data_only=True)
            ws = wb.active
            it = ws.iter_rows(values_only=True)
            encabezados = [str(c or "").strip().lower() for c in next(it, [])]
            for row in it:
                if not any(row):
                    continue
                filas.append({encabezados[i]: row[i] for i in range(min(len(encabezados), len(row)))})
        else:
            import csv
            with open(ruta, "r", encoding="utf-8-sig") as fh:
                muestra = fh.read(2048)
                fh.seek(0)
                delim = ";" if muestra.count(";") >= muestra.count(",") else ","
                lector = csv.DictReader(fh, delimiter=delim)
                for row in lector:
                    filas.append({(k or "").strip().lower(): v for k, v in row.items()})

        creados = 0
        actualizados = 0
        errores = []
        for idx, f in enumerate(filas, start=2):
            barras = str(f.get("codigo_barras") or "").strip()
            nombre = str(f.get("nombre") or "").strip()
            if not barras or not nombre:
                errores.append(f"Fila {idx}: codigo_barras y nombre son obligatorios.")
                continue
            existente = self.bd.uno("SELECT id FROM productos WHERE codigo_barras=?", (barras,))
            datos = {
                "codigo_barras": barras,
                "codigo_interno": str(f.get("codigo_interno") or "").strip(),
                "nombre": nombre,
                "descripcion": str(f.get("descripcion") or "").strip(),
                "categoria": str(f.get("categoria") or "General").strip() or "General",
                "marca": str(f.get("marca") or "").strip(),
                "referencia": str(f.get("referencia") or "").strip(),
                "unidad": str(f.get("unidad") or "Unidad").strip() or "Unidad",
                "costo": float(f.get("costo") or 0),
                "precio_venta": float(f.get("precio_venta") or 0),
                "impuesto_tarifa": float(f.get("impuesto_tarifa") or CONFIG.tarifa_impuesto),
                "stock": float(f.get("stock_inicial") or f.get("stock") or 0),
                "stock_minimo": float(f.get("stock_minimo") or CONFIG.entero("stock_minimo_defecto", 5)),
                "stock_maximo": float(f.get("stock_maximo") or 0),
                "ubicacion": str(f.get("ubicacion") or "").strip(),
                "usuario": usuario,
            }
            try:
                if existente:
                    self.guardar_producto(datos, existente["id"])
                    actualizados += 1
                else:
                    self.guardar_producto(datos, None)
                    creados += 1
            except Exception as exc:  # noqa: BLE001
                errores.append(f"Fila {idx} ({barras}): {exc}")
        Seguridad(self.bd).registrar(
            usuario, "Importacion masiva de productos", "PRODUCTOS",
            f"Creados: {creados}, Actualizados: {actualizados}, Errores: {len(errores)}")
        return {"creados": creados, "actualizados": actualizados, "errores": errores}

    def eliminar_producto(self, producto_id: int) -> None:
        usados = self.bd.escalar(
            "SELECT (SELECT COUNT(*) FROM factura_detalle WHERE producto_id=?) + "
            "(SELECT COUNT(*) FROM compra_detalle WHERE producto_id=?)", (producto_id, producto_id), 0)
        if usados:
            self.bd.ejecutar("UPDATE productos SET activo=0 WHERE id=?", (producto_id,))
        else:
            self.bd.ejecutar("DELETE FROM productos WHERE id=?", (producto_id,))

    def entrada_mercancia(self, lineas: list, usuario: str, referencia: str = "",
                          origen: str = "ENTRADA", origen_id: Optional[int] = None,
                          observacion: str = "") -> list:
        """
        Registra una entrada de mercancia escaneada.
        `lineas` = [{producto_id, cantidad, costo_unitario, observacion}]
        Devuelve el resultado por linea con el saldo nuevo.
        """
        if not lineas:
            raise ErrorDatos("No hay productos escaneados para ingresar.")
        resultados = []
        for linea in lineas:
            nuevo = self._aplicar_movimiento(
                int(linea["producto_id"]), "ENTRADA", float(linea["cantidad"]),
                float(linea.get("costo_unitario", 0) or 0), referencia or "Entrada de mercancia",
                origen, origen_id, usuario, linea.get("observacion", observacion),
                permitir_negativo=True)
            resultados.append({"producto_id": linea["producto_id"], "saldo": nuevo})
        return resultados

    def ajustar_inventario(self, producto_id: int, nueva_cantidad: float,
                           usuario: str, motivo: str = "Ajuste manual") -> float:
        producto = self.obtener(producto_id)
        if not producto:
            raise ErrorDatos("El producto indicado no existe.")
        diferencia = float(nueva_cantidad) - float(producto["stock"])
        if abs(diferencia) < 0.0001:
            return float(producto["stock"])
        return self._aplicar_movimiento(
            producto_id, "AJUSTE", diferencia, float(producto["costo"]),
            motivo, "INVENTARIO", producto_id, usuario, motivo,
            permitir_negativo=True)


# ================================================================== VENTAS
class Ventas:
    """Facturacion con descuento automatico de inventario."""

    def __init__(self, base=BD, inventario: Optional[Inventario] = None):
        self.bd = base
        self.inv = inventario or Inventario(base)

    # -------------------------------------------------------- calculo previo
    def calcular_linea(self, producto: dict, cantidad: float,
                       descuento_pct: float = 0.0) -> dict:
        cantidad = float(cantidad or 0)
        precio = float(producto["precio_venta"])
        descuento_pct = max(0.0, min(100.0, float(descuento_pct or 0)))
        bruto = redondear(precio * cantidad)
        descuento = redondear(bruto * descuento_pct / 100.0)
        base_gravable = redondear(bruto - descuento)
        tarifa = float(producto.get("impuesto_tarifa") or 0)
        if CONFIG.booleano("precios_incluyen_impuesto"):
            impuesto = redondear(base_gravable * tarifa / (100.0 + tarifa)) if tarifa else 0.0
            neto = redondear(base_gravable - impuesto)
        else:
            impuesto = redondear(base_gravable * tarifa / 100.0)
            neto = base_gravable
        return {
            "producto_id": producto["id"],
            "codigo_barras": producto["codigo_barras"],
            "descripcion": producto["nombre"],
            "unidad": producto.get("unidad", "Unidad"),
            "cantidad": cantidad,
            "precio_unitario": precio,
            "descuento_pct": descuento_pct,
            "impuesto_tarifa": tarifa,
            "subtotal": bruto,
            "descuento_valor": descuento,
            "neto": neto,
            "impuesto_valor": impuesto,
            "total": redondear(neto + impuesto),
            "costo_unitario": float(producto["costo"]),
        }

    def totalizar(self, lineas: list, descuento_global_pct: float = 0.0) -> dict:
        subtotal = redondear(sum(l["subtotal"] for l in lineas))
        descuento_lineas = redondear(sum(l["descuento_valor"] for l in lineas))
        base = redondear(sum(l["neto"] for l in lineas))
        descuento_global_pct = max(0.0, min(100.0, float(descuento_global_pct or 0)))
        descuento_global = redondear(base * descuento_global_pct / 100.0)
        impuesto = redondear(sum(l["impuesto_valor"] for l in lineas))
        # Si hay descuento global, se reparte proporcionalmente sobre el impuesto
        if descuento_global and base:
            impuesto = redondear(impuesto * (1 - descuento_global / base))
        total = redondear(base - descuento_global + impuesto)
        if CONFIG.booleano("redondeo_total"):
            total = float(round(total))
        costo_total = redondear(sum(l["costo_unitario"] * l["cantidad"] for l in lineas))
        return {
            "subtotal": subtotal,
            "descuento_valor": redondear(descuento_lineas + descuento_global),
            "descuento_pct": descuento_global_pct,
            "base_gravable": redondear(base - descuento_global),
            "impuesto_valor": impuesto,
            "impuesto_tarifa": CONFIG.tarifa_impuesto,
            "total": total,
            "costo_total": costo_total,
            "utilidad": redondear(total - impuesto - costo_total),
            "lineas": len(lineas),
            "unidades": redondear(sum(l["cantidad"] for l in lineas), 3),
        }

    # ------------------------------------------------------------ guardado
    def numero_siguiente(self, vista: bool = True) -> str:
        """Numero que se usara. `vista=False` lo reserva de forma definitiva."""
        if vista:
            siguiente = CONFIG.entero("factura_siguiente", 1)
            ultimo = self.bd.escalar("SELECT MAX(id) FROM facturas", (), 0)
            usado = self.bd.escalar(
                "SELECT COUNT(*) FROM facturas WHERE numero LIKE ?",
                (f"{CONFIG.get('factura_prefijo', 'FV')}%",), 0)
            siguiente = max(siguiente, usado + 1, int(ultimo or 0) + 1)
            return self._formatear_numero(siguiente)
        reservado = self.bd.siguiente_consecutivo("factura")
        CONFIG.set("factura_siguiente", reservado + 1)
        CONFIG.guardar()
        return self._formatear_numero(reservado)

    @staticmethod
    def _formatear_numero(valor: int, prefijo: Optional[str] = None) -> str:
        prefijo = prefijo if prefijo is not None else CONFIG.get("factura_prefijo", "FV")
        return f"{prefijo}-{int(valor):06d}"

    def factura_existe(self, numero: str) -> bool:
        return bool(self.bd.uno("SELECT id FROM facturas WHERE numero=?", (numero,)))

    def guardar_factura(self, datos: dict, lineas: list, usuario: str,
                        numero: Optional[str] = None) -> dict:
        """
        Guarda la factura completa en una sola transaccion:
        descuenta inventario, guarda cabecera y detalle, y registra la bitacora.
        """
        if not lineas:
            raise ErrorDatos("La factura no tiene productos.")
        if not datos.get("cliente_nombre"):
            raise ErrorDatos("Debe indicar el cliente de la factura.")

        # 1) Verificar existencias antes de tocar nada
        for linea in lineas:
            producto = self.inv.obtener(int(linea["producto_id"]))
            if not producto:
                raise ErrorDatos(f"El producto '{linea['descripcion']}' ya no existe.")
            if float(linea["cantidad"]) <= 0:
                raise ErrorDatos("Todas las cantidades deben ser mayores que cero.")
            if float(linea["cantidad"]) > float(producto["stock"]) and \
                    not CONFIG.booleano("permitir_stock_negativo"):
                raise ErrorStock(
                    f"Existencias insuficientes de '{producto['nombre']}'.\n"
                    f"Disponible: {CONFIG.formatear_numero(producto['stock'], 2)} - "
                    f"solicitado: {CONFIG.formatear_numero(linea['cantidad'], 2)}.")

        totales = self.totalizar(lineas, datos.get("descuento_pct", 0))
        numero = numero or self.numero_siguiente(vista=False)
        if self.factura_existe(numero):
            raise ErrorDatos(f"La factura {numero} ya fue registrada.")

        pagos = datos.get("pagos") or []
        forma_pago = datos.get("forma_pago", "Efectivo")
        if pagos:
            pagos_validos = [
                {"medio_pago": p["medio_pago"], "valor": redondear(float(p["valor"] or 0)),
                 "referencia": p.get("referencia", "")}
                for p in pagos if float(p.get("valor") or 0) > 0
            ]
            if not pagos_validos:
                raise ErrorDatos("Debe registrar al menos un medio de pago con valor mayor a cero.")
            suma_pagos = redondear(sum(p["valor"] for p in pagos_validos))
            if abs(suma_pagos - float(totales["total"])) > 0.05:
                raise ErrorDatos(
                    f"La suma de los pagos ({CONFIG.formatear_moneda(suma_pagos)}) "
                    f"debe coincidir con el total ({CONFIG.formatear_moneda(totales['total'])}).")
            forma_pago = "Pago mixto" if len(pagos_validos) > 1 else pagos_validos[0]["medio_pago"]
            pagos_resumen = " + ".join(
                f"{p['medio_pago']} {CONFIG.formatear_moneda(p['valor'])}"
                for p in pagos_validos)
        else:
            pagos_validos = [{"medio_pago": forma_pago, "valor": float(totales["total"]),
                              "referencia": ""}]
            pagos_resumen = f"{forma_pago} {CONFIG.formatear_moneda(totales['total'])}"

        credito_valor = redondear(sum(
            p["valor"] for p in pagos_validos if p["medio_pago"].lower() in ("credito", "crédito")))
        estado = datos.get("estado") or ("Credito" if credito_valor > 0 else "Pagada")
        fecha_fac = datos.get("fecha") or ahora()
        dias_cred = int(datos.get("dias_credito", 30) or 30)
        fecha_venc = datos.get("fecha_vencimiento") or (
            date.today() + timedelta(days=dias_cred)).strftime("%Y-%m-%d")

        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO facturas(numero, fecha, cliente_id, cliente_nombre, "
                "cliente_doc, cliente_tel, cliente_dir, cliente_correo, subtotal, "
                "descuento_valor, descuento_pct, impuesto_valor, impuesto_tarifa, total, "
                "costo_total, utilidad, forma_pago, pagos_resumen, estado, estado_dian, "
                "cotizacion_id, fecha_vencimiento, saldo_pendiente, observaciones, "
                "usuario, anulada, creado) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)",
                (numero, fecha_fac, datos.get("cliente_id"),
                 datos["cliente_nombre"], datos.get("cliente_doc", ""),
                 datos.get("cliente_tel", ""), datos.get("cliente_dir", ""),
                 datos.get("cliente_correo", ""), totales["subtotal"],
                 totales["descuento_valor"], totales["descuento_pct"],
                 totales["impuesto_valor"], totales["impuesto_tarifa"], totales["total"],
                 totales["costo_total"], totales["utilidad"],
                 forma_pago, pagos_resumen, estado, "Pendiente de emision",
                 datos.get("cotizacion_id"), fecha_venc if credito_valor > 0 else "",
                 credito_valor, datos.get("observaciones", ""), usuario, ahora()))
            factura_id = cur.lastrowid

            for linea in lineas:
                self.bd.ejecutar(
                    "INSERT INTO factura_detalle(factura_id, producto_id, codigo_barras, "
                    "descripcion, unidad, cantidad, precio_unitario, descuento_pct, "
                    "impuesto_tarifa, subtotal, impuesto_valor, total, costo_unitario) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (factura_id, linea["producto_id"], linea.get("codigo_barras", ""),
                     linea["descripcion"], linea.get("unidad", "Unidad"),
                     linea["cantidad"], linea["precio_unitario"],
                     linea.get("descuento_pct", 0), linea.get("impuesto_tarifa", 0),
                     linea["subtotal"], linea.get("impuesto_valor", 0),
                     linea["total"], linea.get("costo_unitario", 0)))
                self.inv._aplicar_movimiento(  # noqa: SLF001
                    int(linea["producto_id"]), "SALIDA", -abs(float(linea["cantidad"])),
                    float(linea.get("costo_unitario", 0) or 0),
                    f"Factura {numero}", "VENTA", factura_id, usuario,
                    f"Venta factura {numero}",
                    permitir_negativo=CONFIG.booleano("permitir_stock_negativo"))

            # Registrar pagos y movimiento en caja abierta si aplica
            sesion = self.bd.uno(
                "SELECT id FROM cash_sessions WHERE estado='Abierta' ORDER BY id DESC LIMIT 1")
            sesion_id = sesion["id"] if sesion else None
            for p in pagos_validos:
                medio = p["medio_pago"]
                val = p["valor"]
                self.bd.ejecutar(
                    "INSERT INTO payments(fecha, origen, origen_id, medio_pago, valor, "
                    "referencia, sesion_caja_id, usuario) VALUES(?,?,?,?,?,?,?,?)",
                    (fecha_fac, "VENTA", factura_id, medio, val,
                     p.get("referencia", ""), sesion_id, usuario))
                if sesion_id and medio.lower() not in ("credito", "crédito"):
                    self.bd.ejecutar(
                        "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, "
                        "concepto, valor, origen, origen_id, usuario, observacion) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (sesion_id, fecha_fac, "INGRESO", medio,
                         f"Venta {numero}", val, "VENTA", factura_id, usuario,
                         datos["cliente_nombre"]))
                    col_caja = ("ingresos_efectivo"
                                if medio.lower() == "efectivo" else "ingresos_otros")
                    self.bd.ejecutar(
                        f"UPDATE cash_sessions SET {col_caja} = {col_caja} + ? WHERE id=?",
                        (val, sesion_id))

            # Registrar cuenta por cobrar si hay porcion a credito
            if credito_valor > 0:
                self.bd.ejecutar(
                    "INSERT INTO accounts_receivable(factura_id, cliente_id, cliente_nombre, "
                    "numero_documento, fecha_emision, fecha_vencimiento, valor_original, "
                    "saldo_pendiente, estado, observaciones) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (factura_id, datos.get("cliente_id"), datos["cliente_nombre"],
                     numero, str(fecha_fac)[:10], fecha_venc,
                     credito_valor, credito_valor, "Pendiente",
                     datos.get("observaciones", "")))

            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise

        CONFIG.set("factura_siguiente", max(
            CONFIG.entero("factura_siguiente", 1),
            int(numero.split("-")[-1]) + 1 if numero.split("-")[-1].isdigit() else 1))
        CONFIG.guardar()
        return {"id": factura_id, "numero": numero, **totales}

    # ------------------------------------------------------------- consulta
    def obtener_factura(self, factura_id: int) -> Optional[dict]:
        factura = self.bd.uno("""
            SELECT f.*, u.nombre AS usuario_nombre
            FROM facturas f LEFT JOIN usuarios u ON u.usuario = f.usuario
            WHERE f.id=?""", (factura_id,))
        if not factura:
            return None
        factura["detalle"] = self.bd.todos(
            "SELECT * FROM factura_detalle WHERE factura_id=? ORDER BY id", (factura_id,))
        factura["abonos"] = 0.0
        return factura

    def listar(self, desde: str = "", hasta: str = "", filtro: str = "",
               cliente_id: Optional[int] = None, limite: int = 500,
               incluir_anuladas: bool = True) -> list:
        sql = "SELECT * FROM facturas WHERE 1=1"
        params: list = []
        if desde:
            sql += " AND date(fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(fecha) <= date(?)"
            params.append(hasta)
        if filtro:
            sql += (" AND (numero LIKE ? OR cliente_nombre LIKE ? OR cliente_doc LIKE ? "
                    "OR usuario LIKE ?)")
            params += [f"%{filtro}%"] * 4
        if cliente_id:
            sql += " AND cliente_id=?"
            params.append(cliente_id)
        if not incluir_anuladas:
            sql += " AND anulada=0"
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)

    def anular_factura(self, factura_id: int, usuario: str, motivo: str) -> None:
        factura = self.bd.uno("SELECT * FROM facturas WHERE id=?", (factura_id,))
        if not factura:
            raise ErrorDatos("La factura no existe.")
        if factura["anulada"]:
            raise ErrorDatos("La factura ya estaba anulada.")
        detalle = self.bd.todos(
            "SELECT * FROM factura_detalle WHERE factura_id=?", (factura_id,))
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            for linea in detalle:
                self.inv._aplicar_movimiento(  # noqa: SLF001
                    linea["producto_id"], "DEVOLUCION", abs(float(linea["cantidad"])),
                    float(linea["costo_unitario"]), f"Anulacion factura {factura['numero']}",
                    "ANULACION", factura_id, usuario, motivo or "Anulacion de factura",
                    permitir_negativo=True)
            self.bd.ejecutar(
                "UPDATE facturas SET anulada=1, estado='Anulada', saldo_pendiente=0, "
                "observaciones=? WHERE id=?",
                ((factura["observaciones"] or "") + f" | ANULADA: {motivo}", factura_id))
            self.bd.ejecutar(
                "UPDATE accounts_receivable SET estado='Anulada', saldo_pendiente=0 "
                "WHERE factura_id=?",
                (factura_id,))
            sesion = self.bd.uno(
                "SELECT id FROM cash_sessions WHERE estado='Abierta' ORDER BY id DESC LIMIT 1")
            if sesion and factura.get("forma_pago", "").lower() not in ("credito", "crédito"):
                ef_pagado = float(self.bd.escalar(
                    "SELECT COALESCE(SUM(valor),0) FROM payments "
                    "WHERE origen='VENTA' AND origen_id=? AND lower(medio_pago)='efectivo'",
                    (factura_id,), 0.0))
                if ef_pagado > 0:
                    self.bd.ejecutar(
                        "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, "
                        "concepto, valor, origen, origen_id, usuario, observacion) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (sesion["id"], ahora(), "EGRESO", "Efectivo",
                         f"Anulacion {factura['numero']}", ef_pagado,
                         "ANULACION", factura_id, usuario, motivo))
                    self.bd.ejecutar(
                        "UPDATE cash_sessions SET egresos_efectivo = egresos_efectivo + ? "
                        "WHERE id=?", (ef_pagado, sesion["id"]))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise
        Seguridad(self.bd).registrar(
            usuario, "Anulacion de factura", "FACTURACION",
            f"{factura['numero']} - {motivo}")

    def registrar_devolucion(self, factura_id: int, items: list, usuario: str,
                             motivo: str = "", reintegrar_caja: bool = True) -> dict:
        """Registra una devolucion parcial o total de venta con reintegro de stock."""
        factura = self.obtener_factura(factura_id)
        if not factura:
            raise ErrorDatos("La factura no existe.")
        if factura["anulada"]:
            raise ErrorDatos("La factura esta anulada.")
        if not items:
            raise ErrorDatos("Debe indicar al menos un producto a devolver.")

        det_por_prod = {int(d["producto_id"]): d for d in factura["detalle"]}
        dev_previas = {
            int(r["producto_id"]): float(r["devuelto"] or 0)
            for r in self.bd.todos("""
                SELECT i.producto_id, SUM(i.cantidad) AS devuelto
                FROM sales_return_items i
                JOIN sales_returns r ON r.id = i.devolucion_id
                WHERE r.factura_id=? GROUP BY i.producto_id""", (factura_id,))
        }

        lineas_ok = []
        subtotal = 0.0
        impuesto = 0.0
        total = 0.0
        for it in items:
            pid = int(it["producto_id"])
            cant = float(it.get("cantidad") or 0)
            if cant <= 0:
                continue
            orig = det_por_prod.get(pid)
            if not orig:
                raise ErrorDatos("El producto indicado no pertenece a la factura.")
            disponible = float(orig["cantidad"]) - dev_previas.get(pid, 0.0)
            if cant > disponible + 0.0001:
                raise ErrorDatos(
                    f"Cantidad a devolver ({cant}) supera lo disponible ({disponible}) "
                    f"para '{orig['descripcion']}'.")
            prop = cant / float(orig["cantidad"])
            sub_l = redondear(float(orig["subtotal"]) * prop)
            imp_l = redondear(float(orig["impuesto_valor"]) * prop)
            tot_l = redondear(float(orig["total"]) * prop)
            subtotal += sub_l
            impuesto += imp_l
            total += tot_l
            lineas_ok.append({
                "producto_id": pid,
                "codigo_barras": orig["codigo_barras"],
                "descripcion": orig["descripcion"],
                "cantidad": cant,
                "precio_unitario": float(orig["precio_unitario"]),
                "impuesto_tarifa": float(orig["impuesto_tarifa"]),
                "costo_unitario": float(orig["costo_unitario"]),
                "total": tot_l,
            })

        if not lineas_ok:
            raise ErrorDatos("No hay cantidades validas para devolver.")

        prefijo = CONFIG.get("devolucion_prefijo", "DEV") or "DEV"
        numero_dev = f"{prefijo}-{self.bd.siguiente_consecutivo('devolucion'):06d}"
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO sales_returns(numero, factura_id, factura_numero, fecha, "
                "motivo, subtotal, impuesto_valor, total, reintegrar_caja, usuario, creado) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (numero_dev, factura_id, factura["numero"], ahora(), motivo,
                 redondear(subtotal), redondear(impuesto), redondear(total),
                 1 if reintegrar_caja else 0, usuario, ahora()))
            dev_id = cur.lastrowid
            for l in lineas_ok:
                self.bd.ejecutar(
                    "INSERT INTO sales_return_items(devolucion_id, producto_id, codigo_barras, "
                    "descripcion, cantidad, precio_unitario, impuesto_tarifa, total) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (dev_id, l["producto_id"], l["codigo_barras"], l["descripcion"],
                     l["cantidad"], l["precio_unitario"], l["impuesto_tarifa"], l["total"]))
                self.inv._aplicar_movimiento(  # noqa: SLF001
                    l["producto_id"], "DEVOLUCION_CLIENTE", abs(l["cantidad"]),
                    l["costo_unitario"], f"Devolucion {numero_dev}",
                    "DEVOLUCION", dev_id, usuario,
                    f"{motivo or 'Devolucion'} (Fact. {factura['numero']})",
                    permitir_negativo=True)

            # Ajustar CxC si existe o registrar egreso en caja abierta
            cxc = self.bd.uno(
                "SELECT * FROM accounts_receivable WHERE factura_id=? AND saldo_pendiente > 0",
                (factura_id,))
            restante_dev = redondear(total)
            if cxc:
                abono_cxc = min(float(cxc["saldo_pendiente"]), restante_dev)
                nuevo_saldo = redondear(float(cxc["saldo_pendiente"]) - abono_cxc)
                self.bd.ejecutar(
                    "UPDATE accounts_receivable SET saldo_pendiente=?, estado=? WHERE id=?",
                    (nuevo_saldo, "Pagada" if nuevo_saldo <= 0 else "Parcial", cxc["id"]))
                self.bd.ejecutar(
                    "UPDATE facturas SET saldo_pendiente=? WHERE id=?",
                    (nuevo_saldo, factura_id))
                restante_dev = redondear(restante_dev - abono_cxc)

            if reintegrar_caja and restante_dev > 0:
                sesion = self.bd.uno(
                    "SELECT id FROM cash_sessions WHERE estado='Abierta' ORDER BY id DESC LIMIT 1")
                if sesion:
                    self.bd.ejecutar(
                        "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, "
                        "concepto, valor, origen, origen_id, usuario, observacion) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (sesion["id"], ahora(), "EGRESO", "Efectivo",
                         f"Devolucion {numero_dev}", restante_dev,
                         "DEVOLUCION", dev_id, usuario, factura["numero"]))
                    self.bd.ejecutar(
                        "UPDATE cash_sessions SET egresos_efectivo = egresos_efectivo + ? "
                        "WHERE id=?", (restante_dev, sesion["id"]))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise

        Seguridad(self.bd).registrar(
            usuario, "Devolucion de venta", "FACTURACION",
            f"{numero_dev} sobre {factura['numero']} por {CONFIG.formatear_moneda(total)}")
        return {"id": dev_id, "numero": numero_dev, "total": redondear(total)}

    # -------------------------------------------------------------- reportes
    def resumen_periodo(self, desde: str, hasta: str) -> dict:
        fila = self.bd.uno("""
            SELECT COUNT(*) AS facturas, COALESCE(SUM(total),0) AS total,
                   COALESCE(SUM(impuesto_valor),0) AS impuesto,
                   COALESCE(SUM(descuento_valor),0) AS descuento,
                   COALESCE(SUM(utilidad),0) AS utilidad,
                   COALESCE(SUM(costo_total),0) AS costo
            FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)""",
            (desde, hasta)) or {}
        unidades = float(self.bd.escalar("""
            SELECT COALESCE(SUM(d.cantidad),0) FROM factura_detalle d
            JOIN facturas f ON f.id = d.factura_id
            WHERE f.anulada=0 AND date(f.fecha) BETWEEN date(?) AND date(?)""",
            (desde, hasta), 0.0))
        fila["unidades"] = unidades
        fila["ticket_promedio"] = (fila.get("total", 0) / fila["facturas"]) if fila.get("facturas") else 0.0
        return fila

    def ventas_por_dia(self, desde: str, hasta: str) -> list:
        return self.bd.todos("""
            SELECT date(fecha) AS dia, COUNT(*) AS facturas, SUM(total) AS total,
                   SUM(utilidad) AS utilidad
            FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)
            GROUP BY date(fecha) ORDER BY dia""", (desde, hasta))

    def ventas_por_semana(self, desde: str, hasta: str) -> list:
        """Ventas agrupadas por semana ISO (lunes a domingo)."""
        filas = self.bd.todos("""
            SELECT strftime('%Y-%W', fecha) AS clave,
                   MIN(date(fecha)) AS inicio,
                   MAX(date(fecha)) AS fin,
                   COUNT(*) AS facturas,
                   SUM(total) AS total,
                   SUM(utilidad) AS utilidad
            FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)
            GROUP BY strftime('%Y-%W', fecha) ORDER BY clave""", (desde, hasta))
        for fila in filas:
            fila["semana"] = (f"Semana del {fecha_legible(fila['inicio'])} "
                              f"al {fecha_legible(fila['fin'])}")
        return filas

    def ventas_por_mes(self, desde: str, hasta: str) -> list:
        """Ventas agrupadas por mes calendario."""
        filas = self.bd.todos("""
            SELECT strftime('%Y-%m', fecha) AS clave, COUNT(*) AS facturas,
                   SUM(total) AS total, SUM(utilidad) AS utilidad
            FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)
            GROUP BY strftime('%Y-%m', fecha) ORDER BY clave""", (desde, hasta))
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                 "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        for fila in filas:
            try:
                anio, mes = fila["clave"].split("-")
                fila["mes"] = f"{meses[int(mes) - 1].capitalize()} {anio}"
            except (ValueError, IndexError):
                fila["mes"] = fila["clave"]
        return filas

    def cuentas_por_cobrar(self, limite: int = 500) -> list:
        """Facturas a credito que siguen pendientes de pago."""
        return self.bd.todos("""
            SELECT * FROM facturas
            WHERE anulada=0 AND (forma_pago='Credito' OR estado='Credito'
                                 OR estado='Pendiente')
            ORDER BY date(fecha) ASC LIMIT ?""", (limite,))

    def ventas_por_forma_pago(self, desde: str, hasta: str) -> list:
        return self.bd.todos("""
            SELECT forma_pago, COUNT(*) AS facturas, SUM(total) AS total
            FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)
            GROUP BY forma_pago ORDER BY total DESC""", (desde, hasta))

    def productos_mas_vendidos(self, desde: str, hasta: str, limite: int = 20) -> list:
        return self.bd.todos("""
            SELECT d.producto_id, d.codigo_barras, d.descripcion,
                   SUM(d.cantidad) AS unidades, SUM(d.total) AS total,
                   SUM((d.precio_unitario - d.costo_unitario) * d.cantidad) AS utilidad
            FROM factura_detalle d JOIN facturas f ON f.id = d.factura_id
            WHERE f.anulada=0 AND date(f.fecha) BETWEEN date(?) AND date(?)
            GROUP BY d.producto_id, d.codigo_barras, d.descripcion
            ORDER BY unidades DESC LIMIT ?""", (desde, hasta, limite))

    def productos_rentables(self, desde: str, hasta: str, limite: int = 20) -> list:
        filas = self.bd.todos("""
            SELECT d.producto_id, d.codigo_barras, d.descripcion,
                   SUM(d.cantidad) AS unidades,
                   SUM(d.total) AS venta,
                   SUM(d.costo_unitario * d.cantidad) AS costo,
                   SUM((d.precio_unitario - d.costo_unitario) * d.cantidad) AS utilidad
            FROM factura_detalle d JOIN facturas f ON f.id = d.factura_id
            WHERE f.anulada=0 AND date(f.fecha) BETWEEN date(?) AND date(?)
            GROUP BY d.producto_id, d.codigo_barras, d.descripcion""", (desde, hasta))
        for fila in filas:
            venta = float(fila["venta"] or 0)
            fila["margen"] = (float(fila["utilidad"] or 0) / venta * 100.0) if venta else 0.0
        filas.sort(key=lambda f: float(f["utilidad"] or 0), reverse=True)
        return filas[:limite]

    def ventas_por_categoria(self, desde: str, hasta: str) -> list:
        return self.bd.todos("""
            SELECT p.categoria, SUM(d.cantidad) AS unidades, SUM(d.total) AS total,
                   SUM((d.precio_unitario - d.costo_unitario) * d.cantidad) AS utilidad
            FROM factura_detalle d
            JOIN facturas f ON f.id = d.factura_id
            JOIN productos p ON p.id = d.producto_id
            WHERE f.anulada=0 AND date(f.fecha) BETWEEN date(?) AND date(?)
            GROUP BY p.categoria ORDER BY total DESC""", (desde, hasta))

    def ventas_por_cliente(self, desde: str, hasta: str, limite: int = 30) -> list:
        return self.bd.todos("""
            SELECT cliente_nombre, COUNT(*) AS facturas, SUM(total) AS total
            FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)
            GROUP BY cliente_nombre ORDER BY total DESC LIMIT ?""", (desde, hasta, limite))


# ================================================================= COMPRAS
class Compras:
    """Compras a proveedores: la mercancia entra escaneando el codigo de barras."""

    def __init__(self, base=BD, inventario: Optional[Inventario] = None):
        self.bd = base
        self.inv = inventario or Inventario(base)

    def numero_siguiente(self, tipo: str = "Compra") -> str:
        if tipo == "Orden":
            reservado = self.bd.siguiente_consecutivo("orden_compra")
            return f"{CONFIG.get('orden_prefijo', 'OC')}-{reservado:06d}"
        reservado = self.bd.siguiente_consecutivo("compra")
        return f"{CONFIG.get('compra_prefijo', 'FC')}-{reservado:06d}"

    def guardar_compra(self, datos: dict, lineas: list, usuario: str,
                       numero: Optional[str] = None) -> dict:
        if not lineas:
            raise ErrorDatos("La compra no tiene productos.")
        if not datos.get("proveedor_nombre"):
            raise ErrorDatos("Debe indicar el proveedor de la compra.")
        tipo = datos.get("tipo", "Compra")
        es_orden = tipo == "Orden"
        estado = datos.get("estado") or ("Pendiente" if es_orden else "Recibida")
        subtotal = redondear(sum(float(l["cantidad"]) * float(l["costo_unitario"])
                                 for l in lineas))
        tarifa = CONFIG.tarifa_impuesto
        con_impuesto = CONFIG.booleano("compras_con_impuesto", False)
        impuesto = redondear(subtotal * tarifa / 100.0) if con_impuesto else 0.0
        total = redondear(subtotal + impuesto)
        numero = numero or self.numero_siguiente(tipo)
        forma_pago = datos.get("forma_pago", "Efectivo")
        dias_credito = int(datos.get("dias_credito", 30 if forma_pago == "Credito" else 0) or 0)
        es_credito = forma_pago.lower() in ("credito", "crédito")
        fecha_compra = datos.get("fecha") or ahora()
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO compras(numero, tipo, fecha, fecha_recepcion, proveedor_id, "
                "proveedor_nombre, factura_proveedor, subtotal, impuesto_valor, total, "
                "forma_pago, dias_credito, saldo_pendiente, estado, observaciones, usuario, creado) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (numero, tipo, fecha_compra, "" if es_orden else fecha_compra,
                 datos.get("proveedor_id"), datos["proveedor_nombre"],
                 datos.get("factura_proveedor", ""), subtotal, impuesto, total,
                 forma_pago, dias_credito, total if (es_credito and not es_orden) else 0.0,
                 estado, datos.get("observaciones", ""), usuario, ahora()))
            compra_id = cur.lastrowid
            for linea in lineas:
                self.bd.ejecutar(
                    "INSERT INTO compra_detalle(compra_id, producto_id, codigo_barras, "
                    "descripcion, cantidad, costo_unitario, total) VALUES(?,?,?,?,?,?,?)",
                    (compra_id, linea["producto_id"], linea.get("codigo_barras", ""),
                     linea["descripcion"], linea["cantidad"], linea["costo_unitario"],
                     redondear(float(linea["cantidad"]) * float(linea["costo_unitario"]))))
                if not es_orden:
                    self._ingresar_linea_compra(
                        compra_id, numero, datos["proveedor_nombre"], linea, usuario)
            if not es_orden and es_credito:
                self._crear_cxp_compra(
                    compra_id, datos, numero, fecha_compra, dias_credito, total)
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise
        Seguridad(self.bd).registrar(
            usuario,
            "Orden de compra" if es_orden else "Registro de compra",
            "COMPRAS", f"{numero} - {datos['proveedor_nombre']} ({CONFIG.formatear_moneda(total)})")
        return {"id": compra_id, "numero": numero, "subtotal": subtotal,
                "impuesto": impuesto, "total": total, "estado": estado}

    def _ingresar_linea_compra(self, compra_id: int, numero: str, proveedor: str,
                               linea: dict, usuario: str) -> None:
        self.inv._aplicar_movimiento(  # noqa: SLF001
            int(linea["producto_id"]), "ENTRADA_COMPRA", abs(float(linea["cantidad"])),
            float(linea["costo_unitario"]), f"Compra {numero}", "COMPRA",
            compra_id, usuario, f"Compra a {proveedor}", permitir_negativo=True)
        if linea.get("actualizar_costo", True):
            self.bd.ejecutar("UPDATE productos SET costo=?, actualizado=? WHERE id=?",
                             (float(linea["costo_unitario"]), ahora(),
                              int(linea["producto_id"])))

    def _crear_cxp_compra(self, compra_id: int, datos: dict, numero: str,
                          fecha_compra: str, dias_credito: int, total: float) -> None:
        venc = (date.today() + timedelta(days=max(1, dias_credito))).strftime("%Y-%m-%d")
        self.bd.ejecutar(
            "INSERT INTO accounts_payable(compra_id, proveedor_id, proveedor_nombre, "
            "numero_documento, fecha_emision, fecha_vencimiento, valor_original, "
            "saldo_pendiente, estado, observaciones) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (compra_id, datos.get("proveedor_id"), datos["proveedor_nombre"],
             datos.get("factura_proveedor") or numero, str(fecha_compra)[:10],
             venc, total, total, "Pendiente", datos.get("observaciones", "")))

    def recibir_orden(self, compra_id: int, usuario: str,
                      factura_proveedor: str = "") -> dict:
        """Confirma la recepcion de una orden de compra e ingresa el stock."""
        compra = self.obtener(compra_id)
        if not compra:
            raise ErrorDatos("La orden de compra no existe.")
        if compra["estado"] == "Recibida":
            raise ErrorDatos("Esta compra ya fue recibida en inventario.")
        fecha_rec = ahora()
        es_credito = compra.get("forma_pago", "").lower() in ("credito", "crédito")
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            for linea in compra["detalle"]:
                self._ingresar_linea_compra(
                    compra_id, compra["numero"], compra["proveedor_nombre"],
                    linea, usuario)
            self.bd.ejecutar(
                "UPDATE compras SET estado='Recibida', fecha_recepcion=?, "
                "factura_proveedor=COALESCE(NULLIF(?,''), factura_proveedor), "
                "saldo_pendiente=? WHERE id=?",
                (fecha_rec, factura_proveedor,
                 compra["total"] if es_credito else 0.0, compra_id))
            if es_credito:
                self._crear_cxp_compra(
                    compra_id, compra, compra["numero"], fecha_rec,
                    int(compra.get("dias_credito") or 30), float(compra["total"]))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise
        Seguridad(self.bd).registrar(
            usuario, "Recepcion de orden de compra", "COMPRAS", compra["numero"])
        return self.obtener(compra_id)

    def listar(self, desde: str = "", hasta: str = "", filtro: str = "",
               limite: int = 500) -> list:
        sql = "SELECT * FROM compras WHERE 1=1"
        params: list = []
        if desde:
            sql += " AND date(fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(fecha) <= date(?)"
            params.append(hasta)
        if filtro:
            sql += " AND (numero LIKE ? OR proveedor_nombre LIKE ? OR factura_proveedor LIKE ?)"
            params += [f"%{filtro}%"] * 3
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)

    def obtener(self, compra_id: int) -> Optional[dict]:
        compra = self.bd.uno("SELECT * FROM compras WHERE id=?", (compra_id,))
        if not compra:
            return None
        compra["detalle"] = self.bd.todos(
            "SELECT * FROM compra_detalle WHERE compra_id=? ORDER BY id", (compra_id,))
        return compra

    def resumen_periodo(self, desde: str, hasta: str) -> dict:
        return self.bd.uno("""
            SELECT COUNT(*) AS compras, COALESCE(SUM(total),0) AS total
            FROM compras WHERE date(fecha) BETWEEN date(?) AND date(?)""",
            (desde, hasta)) or {"compras": 0, "total": 0}

    def por_proveedor(self, desde: str, hasta: str) -> list:
        return self.bd.todos("""
            SELECT proveedor_nombre, COUNT(*) AS compras, SUM(total) AS total
            FROM compras WHERE date(fecha) BETWEEN date(?) AND date(?)
            GROUP BY proveedor_nombre ORDER BY total DESC""", (desde, hasta))


# ================================================================ TERCEROS
class Terceros:
    """Clientes y proveedores."""

    def __init__(self, base=BD):
        self.bd = base

    # ------------------------------------------------------------ clientes
    def guardar_cliente(self, datos: dict, cliente_id: Optional[int] = None) -> int:
        nombre = (datos.get("nombre") or "").strip()
        if not nombre:
            raise ErrorDatos("El nombre del cliente es obligatorio.")
        campos = dict(
            tipo_identificacion=datos.get("tipo_identificacion", "CC") or "CC",
            identificacion=datos.get("identificacion", "") or "",
            nombre=nombre,
            telefono=datos.get("telefono", "") or "",
            direccion=datos.get("direccion", "") or "",
            correo=datos.get("correo", "") or "",
            ciudad=datos.get("ciudad", "") or "",
            tipo=datos.get("tipo", "Cliente") or "Cliente",
            responsabilidades=datos.get("responsabilidades", "") or "",
            cupo_credito=float(datos.get("cupo_credito", 0) or 0),
            estado=datos.get("estado", "Activo") or "Activo",
            notas=datos.get("notas", "") or "",
        )
        if cliente_id:
            asignaciones = ", ".join(f"{c}=?" for c in campos)
            self.bd.ejecutar(f"UPDATE clientes SET {asignaciones} WHERE id=?",
                             list(campos.values()) + [cliente_id])
            return cliente_id
        columnas = ", ".join(campos) + ", creado"
        marcas = ", ".join("?" for _ in campos) + ", ?"
        return self.bd.ejecutar(
            f"INSERT INTO clientes({columnas}) VALUES({marcas})",
            list(campos.values()) + [ahora()]).lastrowid

    def eliminar_cliente(self, cliente_id: int) -> None:
        facturas = self.bd.escalar(
            "SELECT COUNT(*) FROM facturas WHERE cliente_id=?", (cliente_id,), 0)
        if facturas:
            raise ErrorDatos("No se puede eliminar: el cliente tiene facturas asociadas.")
        self.bd.ejecutar("DELETE FROM clientes WHERE id=?", (cliente_id,))

    def listar_clientes(self, filtro: str = "", solo_activos: bool = False) -> list:
        sql = "SELECT * FROM clientes WHERE 1=1"
        params: list = []
        if solo_activos:
            sql += " AND COALESCE(estado, 'Activo')='Activo'"
        if filtro:
            sql += (" AND (nombre LIKE ? OR identificacion LIKE ? OR telefono LIKE ? "
                    "OR correo LIKE ?)")
            params += [f"%{filtro}%"] * 4
        sql += " ORDER BY nombre COLLATE NOCASE"
        return self.bd.todos(sql, params)

    def obtener_cliente(self, cliente_id: int) -> Optional[dict]:
        return self.bd.uno("SELECT * FROM clientes WHERE id=?", (cliente_id,))

    def estado_cuenta_cliente(self, cliente_id: int) -> dict:
        filas = self.bd.todos("""
            SELECT * FROM facturas WHERE cliente_id=? AND anulada=0 ORDER BY id DESC""",
            (cliente_id,))
        cotizaciones = self.bd.todos("""
            SELECT * FROM quotes WHERE cliente_id=? ORDER BY id DESC""",
            (cliente_id,))
        total = sum(float(f["total"]) for f in filas)
        saldo_cxc = self.bd.escalar("""
            SELECT COALESCE(SUM(saldo_pendiente), 0)
            FROM accounts_receivable
            WHERE cliente_id=? AND saldo_pendiente > 0 AND estado <> 'Anulada'""",
            (cliente_id,), None)
        if saldo_cxc is None or float(saldo_cxc) == 0:
            credito = sum(
                float(f.get("saldo_pendiente") if float(f.get("saldo_pendiente") or 0) > 0 else f["total"])
                for f in filas if f["forma_pago"] == "Credito" and f.get("estado") != "Pagada"
            )
        else:
            credito = float(saldo_cxc)
        return {"facturas": filas, "cotizaciones": cotizaciones,
                "total": redondear(total),
                "saldo": redondear(credito), "cantidad": len(filas)}

    # --------------------------------------------------------- proveedores
    def guardar_proveedor(self, datos: dict, proveedor_id: Optional[int] = None) -> int:
        nombre = (datos.get("nombre") or "").strip()
        if not nombre:
            raise ErrorDatos("El nombre del proveedor es obligatorio.")
        campos = dict(
            tipo_identificacion=datos.get("tipo_identificacion", "NIT") or "NIT",
            identificacion=datos.get("identificacion", "") or "",
            nombre=nombre,
            contacto=datos.get("contacto", "") or "",
            telefono=datos.get("telefono", "") or "",
            direccion=datos.get("direccion", "") or "",
            correo=datos.get("correo", "") or "",
            ciudad=datos.get("ciudad", "") or "",
            regimen=datos.get("regimen", "") or "",
            condiciones_pago=datos.get("condiciones_pago", "Contado") or "Contado",
            dias_credito=int(datos.get("dias_credito", 0) or 0),
            notas=datos.get("notas", "") or "",
        )
        if proveedor_id:
            asignaciones = ", ".join(f"{c}=?" for c in campos)
            self.bd.ejecutar(f"UPDATE proveedores SET {asignaciones} WHERE id=?",
                             list(campos.values()) + [proveedor_id])
            return proveedor_id
        columnas = ", ".join(campos) + ", creado"
        marcas = ", ".join("?" for _ in campos) + ", ?"
        return self.bd.ejecutar(
            f"INSERT INTO proveedores({columnas}) VALUES({marcas})",
            list(campos.values()) + [ahora()]).lastrowid

    def eliminar_proveedor(self, proveedor_id: int) -> None:
        compras = self.bd.escalar(
            "SELECT COUNT(*) FROM compras WHERE proveedor_id=?", (proveedor_id,), 0)
        if compras:
            raise ErrorDatos("No se puede eliminar: el proveedor tiene compras registradas.")
        self.bd.ejecutar("UPDATE productos SET proveedor_id=NULL WHERE proveedor_id=?",
                         (proveedor_id,))
        self.bd.ejecutar("DELETE FROM proveedores WHERE id=?", (proveedor_id,))

    def listar_proveedores(self, filtro: str = "") -> list:
        sql = """SELECT p.*, (SELECT COUNT(*) FROM productos pr WHERE pr.proveedor_id = p.id)
                 AS productos FROM proveedores p WHERE 1=1"""
        params: list = []
        if filtro:
            sql += (" AND (p.nombre LIKE ? OR p.identificacion LIKE ? OR p.contacto LIKE ? "
                    "OR p.correo LIKE ?)")
            params += [f"%{filtro}%"] * 4
        sql += " ORDER BY p.nombre COLLATE NOCASE"
        return self.bd.todos(sql, params)

    def obtener_proveedor(self, proveedor_id: int) -> Optional[dict]:
        return self.bd.uno("SELECT * FROM proveedores WHERE id=?", (proveedor_id,))

    def historial_proveedor(self, proveedor_id: int) -> dict:
        compras = self.bd.todos(
            "SELECT * FROM compras WHERE proveedor_id=? ORDER BY id DESC", (proveedor_id,))
        productos = self.bd.todos(
            "SELECT * FROM productos WHERE proveedor_id=? ORDER BY nombre COLLATE NOCASE",
            (proveedor_id,))
        precios_historicos = self.bd.todos("""
            SELECT c.numero, c.fecha, d.codigo_barras, d.descripcion,
                   d.cantidad, d.costo_unitario, d.total
            FROM compra_detalle d
            JOIN compras c ON c.id = d.compra_id
            WHERE c.proveedor_id=?
            ORDER BY c.fecha DESC, d.id DESC LIMIT 200""", (proveedor_id,))
        return {"compras": compras, "productos": productos,
                "precios_historicos": precios_historicos,
                "total": redondear(sum(float(c["total"]) for c in compras))}
