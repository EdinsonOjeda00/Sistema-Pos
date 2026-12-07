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
    return hashlib.sha256(("sif_" + clave).encode("utf-8")).hexdigest()


# ================================================================ SEGURIDAD
PERFILES = {
    "administrador": {
        "etiqueta": "Administrador",
        "modulos": ["panel", "inventario", "facturacion", "compras", "clientes",
                    "proveedores", "reportes", "historial", "configuracion",
                    "usuarios", "respaldo"],
    },
    "vendedor": {
        "etiqueta": "Vendedor",
        "modulos": ["panel", "facturacion", "inventario_consulta", "clientes",
                    "reportes_ventas"],
    },
    "almacenista": {
        "etiqueta": "Almacenista",
        "modulos": ["panel", "inventario", "compras", "proveedores",
                    "reportes_inventario"],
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
        fila = self.bd.uno(
            "SELECT * FROM usuarios WHERE usuario=? AND activo=1", (usuario.strip(),))
        if not fila:
            return None
        if fila["clave_hash"] != hash_clave(clave):
            return None
        return fila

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
            sql += (" AND (nombre LIKE ? OR codigo_barras LIKE ? OR referencia LIKE ? "
                    "OR marca LIKE ? OR descripcion LIKE ?)")
            params += [f"%{filtro}%"] * 5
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
            "SELECT * FROM productos WHERE activo=1 AND stock>0 AND stock<=stock_minimo "
            "ORDER BY stock ASC")

    def agotados(self) -> list:
        return self.bd.todos(
            "SELECT * FROM productos WHERE activo=1 AND stock<=0 ORDER BY nombre COLLATE NOCASE")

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
        if not nombre:
            raise ErrorDatos("El nombre del producto es obligatorio.")
        if not barras:
            raise ErrorDatos("El codigo de barras es obligatorio y debe ser unico.")
        duplicado = self.bd.uno("SELECT id FROM productos WHERE codigo_barras=?", (barras,))
        if duplicado and duplicado["id"] != producto_id:
            raise ErrorDatos(
                f"El codigo de barras {barras} ya esta asignado a otro producto.")
        campos = dict(
            codigo_barras=barras,
            codigo_interno=datos.get("codigo_interno", "") or "",
            nombre=nombre,
            descripcion=datos.get("descripcion", "") or "",
            categoria=datos.get("categoria", "General") or "General",
            marca=datos.get("marca", "") or "",
            referencia=datos.get("referencia", "") or "",
            unidad=datos.get("unidad", "Unidad") or "Unidad",
            costo=float(datos.get("costo", 0) or 0),
            precio_venta=float(datos.get("precio_venta", 0) or 0),
            impuesto_tarifa=float(datos.get("impuesto_tarifa", CONFIG.tarifa_impuesto) or 0),
            stock_minimo=float(datos.get("stock_minimo", CONFIG.entero("stock_minimo_defecto", 5)) or 0),
            ubicacion=datos.get("ubicacion", "") or "",
            proveedor_id=datos.get("proveedor_id"),
        )
        if producto_id:
            asignaciones = ", ".join(f"{c}=?" for c in campos)
            self.bd.ejecutar(
                f"UPDATE productos SET {asignaciones}, actualizado=? WHERE id=?",
                list(campos.values()) + [ahora(), producto_id])
            return producto_id

        stock_inicial = float(datos.get("stock", 0) or 0)
        campos["stock"] = 0
        columnas = ", ".join(campos) + ", activo, creado"
        marcas = ", ".join("?" for _ in campos) + ", 1, ?"
        cur = self.bd.ejecutar(
            f"INSERT INTO productos({columnas}) VALUES({marcas})",
            list(campos.values()) + [ahora()])
        nuevo_id = cur.lastrowid
        if stock_inicial:
            self._aplicar_movimiento(
                nuevo_id, "INICIAL", stock_inicial, campos["costo"],
                "Creacion del producto", "INVENTARIO", nuevo_id,
                datos.get("usuario", "sistema"),
                "Existencia inicial al crear el producto")
        return nuevo_id

    def tiene_historial(self, producto_id: int) -> bool:
        """True si el producto aparece en alguna factura o compra registrada."""
        total = self.bd.escalar(
            "SELECT (SELECT COUNT(*) FROM factura_detalle WHERE producto_id=?) + "
            "(SELECT COUNT(*) FROM compra_detalle WHERE producto_id=?) + "
            "(SELECT COUNT(*) FROM movimientos WHERE producto_id=? AND origen<>'INVENTARIO')",
            (producto_id, producto_id, producto_id), 0)
        return bool(total)

    def eliminar_producto(self, producto_id: int) -> None:
        """
        Quita un producto del catalogo.

        Si nunca se vendio, no se compro ni tuvo movimientos, se borra de verdad.
        Si tiene historial, se marca como inactivo: desaparece del catalogo, de la
        facturacion y del buscador, pero sus facturas y movimientos siguen
        cuadrando. Los movimientos iniciales de carga del catalogo no cuentan
        como historial: esos si permiten el borrado definitivo.
        """
        if self.tiene_historial(producto_id):
            self.bd.ejecutar("UPDATE productos SET activo=0, actualizado=? WHERE id=?",
                             (ahora(), producto_id))
            return
        # Se retiran primero los registros que impiden el borrado (claves foraneas)
        self.bd.ejecutar("DELETE FROM movimientos WHERE producto_id=?", (producto_id,))
        self.bd.ejecutar("DELETE FROM productos WHERE id=?", (producto_id,))

    def reactivar_producto(self, producto_id: int) -> None:
        """Devuelve al catalogo un producto que estaba oculto."""
        self.bd.ejecutar("UPDATE productos SET activo=1, actualizado=? WHERE id=?",
                         (ahora(), producto_id))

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

        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO facturas(numero, fecha, cliente_id, cliente_nombre, "
                "cliente_doc, cliente_tel, cliente_dir, cliente_correo, subtotal, "
                "descuento_valor, descuento_pct, impuesto_valor, impuesto_tarifa, total, "
                "costo_total, utilidad, forma_pago, estado, observaciones, usuario, "
                "anulada, creado) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)",
                (numero, datos.get("fecha") or ahora(), datos.get("cliente_id"),
                 datos["cliente_nombre"], datos.get("cliente_doc", ""),
                 datos.get("cliente_tel", ""), datos.get("cliente_dir", ""),
                 datos.get("cliente_correo", ""), totales["subtotal"],
                 totales["descuento_valor"], totales["descuento_pct"],
                 totales["impuesto_valor"], totales["impuesto_tarifa"], totales["total"],
                 totales["costo_total"], totales["utilidad"],
                 datos.get("forma_pago", "Efectivo"), datos.get("estado", "Pagada"),
                 datos.get("observaciones", ""), usuario, ahora()))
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
                "UPDATE facturas SET anulada=1, estado='Anulada', observaciones=? WHERE id=?",
                ((factura["observaciones"] or "") + f" | ANULADA: {motivo}", factura_id))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise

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

    def numero_siguiente(self) -> str:
        reservado = self.bd.siguiente_consecutivo("compra")
        return f"{CONFIG.get('compra_prefijo', 'FC')}-{reservado:06d}"

    def guardar_compra(self, datos: dict, lineas: list, usuario: str,
                       numero: Optional[str] = None) -> dict:
        if not lineas:
            raise ErrorDatos("La compra no tiene productos.")
        if not datos.get("proveedor_nombre"):
            raise ErrorDatos("Debe indicar el proveedor de la compra.")
        subtotal = redondear(sum(float(l["cantidad"]) * float(l["costo_unitario"])
                                 for l in lineas))
        tarifa = CONFIG.tarifa_impuesto
        con_impuesto = CONFIG.booleano("compras_con_impuesto", False)
        impuesto = redondear(subtotal * tarifa / 100.0) if con_impuesto else 0.0
        total = redondear(subtotal + impuesto)
        numero = numero or self.numero_siguiente()
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO compras(numero, fecha, proveedor_id, proveedor_nombre, "
                "factura_proveedor, subtotal, impuesto_valor, total, forma_pago, estado, "
                "observaciones, usuario, creado) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (numero, datos.get("fecha") or ahora(), datos.get("proveedor_id"),
                 datos["proveedor_nombre"], datos.get("factura_proveedor", ""),
                 subtotal, impuesto, total, datos.get("forma_pago", "Efectivo"),
                 datos.get("estado", "Recibida"), datos.get("observaciones", ""),
                 usuario, ahora()))
            compra_id = cur.lastrowid
            for linea in lineas:
                self.bd.ejecutar(
                    "INSERT INTO compra_detalle(compra_id, producto_id, codigo_barras, "
                    "descripcion, cantidad, costo_unitario, total) VALUES(?,?,?,?,?,?,?)",
                    (compra_id, linea["producto_id"], linea.get("codigo_barras", ""),
                     linea["descripcion"], linea["cantidad"], linea["costo_unitario"],
                     redondear(float(linea["cantidad"]) * float(linea["costo_unitario"]))))
                self.inv._aplicar_movimiento(  # noqa: SLF001
                    int(linea["producto_id"]), "ENTRADA", abs(float(linea["cantidad"])),
                    float(linea["costo_unitario"]), f"Compra {numero}", "COMPRA",
                    compra_id, usuario, f"Compra a {datos['proveedor_nombre']}",
                    permitir_negativo=True)
                # Actualiza costo del producto con el ultimo costo de compra
                if linea.get("actualizar_costo", True):
                    self.bd.ejecutar("UPDATE productos SET costo=?, actualizado=? WHERE id=?",
                                     (float(linea["costo_unitario"]), ahora(),
                                      int(linea["producto_id"])))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise
        return {"id": compra_id, "numero": numero, "subtotal": subtotal,
                "impuesto": impuesto, "total": total}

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
            identificacion=datos.get("identificacion", "") or "",
            nombre=nombre,
            telefono=datos.get("telefono", "") or "",
            direccion=datos.get("direccion", "") or "",
            correo=datos.get("correo", "") or "",
            ciudad=datos.get("ciudad", "") or "",
            tipo=datos.get("tipo", "Cliente") or "Cliente",
            cupo_credito=float(datos.get("cupo_credito", 0) or 0),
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

    def listar_clientes(self, filtro: str = "") -> list:
        sql = "SELECT * FROM clientes WHERE 1=1"
        params: list = []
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
        total = sum(float(f["total"]) for f in filas)
        credito = sum(float(f["total"]) for f in filas if f["forma_pago"] == "Credito")
        return {"facturas": filas, "total": redondear(total),
                "saldo": redondear(credito), "cantidad": len(filas)}

    # --------------------------------------------------------- proveedores
    def guardar_proveedor(self, datos: dict, proveedor_id: Optional[int] = None) -> int:
        nombre = (datos.get("nombre") or "").strip()
        if not nombre:
            raise ErrorDatos("El nombre del proveedor es obligatorio.")
        campos = dict(
            identificacion=datos.get("identificacion", "") or "",
            nombre=nombre,
            contacto=datos.get("contacto", "") or "",
            telefono=datos.get("telefono", "") or "",
            direccion=datos.get("direccion", "") or "",
            correo=datos.get("correo", "") or "",
            ciudad=datos.get("ciudad", "") or "",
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
        return {"compras": compras, "productos": productos,
                "total": redondear(sum(float(c["total"]) for c in compras))}
