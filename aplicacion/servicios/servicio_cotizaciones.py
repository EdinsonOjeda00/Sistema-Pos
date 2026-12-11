# -*- coding: utf-8 -*-
"""
Servicio de Cotizaciones (MOD-007).

Calculos con precision decimal, estados completos, generacion de PDF y
conversion transaccional a venta sin duplicaciones ni descuentos de stock previos.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from config import CONFIG
from database import BD
from servicios import ErrorDatos, ErrorStock, Seguridad, ahora, hoy

ESTADOS_COTIZACION = (
    "Borrador",
    "Pendiente",
    "Enviada",
    "Aceptada",
    "Rechazada",
    "Vencida",
    "Convertida en venta",
    "Anulada",
)


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0))


def _red(valor: Decimal, decimales: int = 2) -> float:
    q = Decimal("1") if decimales <= 0 else Decimal("1." + "0" * decimales)
    return float(valor.quantize(q, rounding=ROUND_HALF_UP))


class ServicioCotizaciones:
    """Gestion completa de cotizaciones y conversion a venta."""

    def __init__(self, base=BD, ventas=None, inventario=None):
        self.bd = base
        self.ventas = ventas
        self.inv = inventario

    # ------------------------------------------------------------- calculos
    @staticmethod
    def calcular_linea(producto: dict, cantidad: float,
                       descuento_pct: float = 0.0,
                       precio_unitario: Optional[float] = None) -> dict:
        cant = _d(cantidad)
        precio = _d(precio_unitario if precio_unitario is not None
                    else producto.get("precio_venta", 0))
        dto_pct = max(Decimal("0"), min(Decimal("100"), _d(descuento_pct)))
        bruto = (precio * cant).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        descuento = (bruto * dto_pct / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)
        base_gravable = bruto - descuento
        tarifa = _d(producto.get("impuesto_tarifa") or 0)
        if CONFIG.booleano("precios_incluyen_impuesto") and tarifa > 0:
            impuesto = (base_gravable * tarifa / (Decimal("100") + tarifa)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)
            neto = base_gravable - impuesto
        else:
            impuesto = (base_gravable * tarifa / Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)
            neto = base_gravable
        return {
            "producto_id": int(producto["id"]),
            "codigo_barras": producto.get("codigo_barras", ""),
            "descripcion": producto.get("nombre") or producto.get("descripcion", ""),
            "unidad": producto.get("unidad", "Unidad"),
            "cantidad": float(cant),
            "precio_unitario": float(precio),
            "descuento_pct": float(dto_pct),
            "impuesto_tarifa": float(tarifa),
            "subtotal": float(bruto),
            "descuento_valor": float(descuento),
            "neto": float(neto),
            "impuesto_valor": float(impuesto),
            "total": float((neto + impuesto).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "costo_unitario": float(producto.get("costo") or 0),
        }

    @staticmethod
    def totalizar(lineas: list, descuento_global_pct: float = 0.0) -> dict:
        subtotal = sum((_d(l["subtotal"]) for l in lineas), Decimal("0"))
        descuento_lineas = sum((_d(l.get("descuento_valor", 0)) for l in lineas), Decimal("0"))
        base = sum((_d(l.get("neto", l["subtotal"])) for l in lineas), Decimal("0"))
        dto_global_pct = max(Decimal("0"), min(Decimal("100"), _d(descuento_global_pct)))
        descuento_global = (base * dto_global_pct / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)
        impuesto = sum((_d(l.get("impuesto_valor", 0)) for l in lineas), Decimal("0"))
        if descuento_global > 0 and base > 0:
            factor = Decimal("1") - (descuento_global / base)
            impuesto = (impuesto * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total = (base - descuento_global + impuesto).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)
        if CONFIG.booleano("redondeo_total"):
            total = total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return {
            "subtotal": _red(subtotal),
            "descuento_valor": _red(descuento_lineas + descuento_global),
            "descuento_pct": float(dto_global_pct),
            "base_gravable": _red(base - descuento_global),
            "impuesto_valor": _red(impuesto),
            "total": _red(total),
            "lineas": len(lineas),
            "unidades": _red(sum((_d(l["cantidad"]) for l in lineas), Decimal("0")), 3),
        }

    # ------------------------------------------------------------ numeracion
    def numero_siguiente(self, vista: bool = True) -> str:
        prefijo = CONFIG.get("cotizacion_prefijo", "COT") or "COT"
        if vista:
            actual = self.bd.escalar(
                "SELECT valor FROM consecutivos WHERE nombre='cotizacion'", (), 0)
            return f"{prefijo}-{int(actual) + 1:06d}"
        reservado = self.bd.siguiente_consecutivo("cotizacion")
        return f"{prefijo}-{reservado:06d}"

    # ------------------------------------------------------------- escritura
    def guardar(self, datos: dict, lineas: list, usuario: str,
                cotizacion_id: Optional[int] = None) -> dict:
        if not lineas:
            raise ErrorDatos("La cotizacion debe tener al menos un producto o servicio.")
        if not (datos.get("cliente_nombre") or "").strip():
            raise ErrorDatos("Debe seleccionar o indicar el cliente de la cotizacion.")
        dto_max = CONFIG.flotante("descuento_maximo", 100.0)
        dto_global = float(datos.get("descuento_pct") or 0)
        if dto_global > dto_max:
            raise ErrorDatos(f"El descuento global no puede superar {dto_max:.0f} %.")

        totales = self.totalizar(lineas, dto_global)
        fecha = datos.get("fecha") or hoy()
        vencimiento = datos.get("fecha_vencimiento") or (
            date.today() + timedelta(days=15)).strftime("%Y-%m-%d")
        estado = datos.get("estado") or "Pendiente"
        if estado not in ESTADOS_COTIZACION:
            estado = "Pendiente"

        if cotizacion_id:
            actual = self.obtener(cotizacion_id)
            if not actual:
                raise ErrorDatos("La cotizacion no existe.")
            if actual["estado"] in ("Convertida en venta", "Anulada"):
                raise ErrorDatos(
                    f"No se puede editar una cotizacion en estado '{actual['estado']}'.")
            numero = actual["numero"]
            try:
                self.bd.cnx.execute("BEGIN IMMEDIATE")
                self.bd.ejecutar(
                    "UPDATE quotes SET fecha=?, fecha_vencimiento=?, cliente_id=?, "
                    "cliente_nombre=?, cliente_doc=?, cliente_tel=?, cliente_dir=?, "
                    "cliente_correo=?, subtotal=?, descuento_valor=?, descuento_pct=?, "
                    "impuesto_valor=?, total=?, estado=?, observaciones=?, "
                    "condiciones_comerciales=?, actualizado=? WHERE id=?",
                    (fecha, vencimiento, datos.get("cliente_id"),
                     datos["cliente_nombre"].strip(), datos.get("cliente_doc", ""),
                     datos.get("cliente_tel", ""), datos.get("cliente_dir", ""),
                     datos.get("cliente_correo", ""), totales["subtotal"],
                     totales["descuento_valor"], totales["descuento_pct"],
                     totales["impuesto_valor"], totales["total"], estado,
                     datos.get("observaciones", ""),
                     datos.get("condiciones_comerciales", ""),
                     ahora(), cotizacion_id))
                self.bd.ejecutar("DELETE FROM quote_items WHERE cotizacion_id=?",
                                 (cotizacion_id,))
                self._insertar_items(cotizacion_id, lineas)
                self.bd.cnx.commit()
            except Exception:
                self.bd.cnx.rollback()
                raise
            Seguridad(self.bd).registrar(
                usuario, "Edicion de cotizacion", "COTIZACIONES",
                f"{numero} por {CONFIG.formatear_moneda(totales['total'])}")
            return {"id": cotizacion_id, "numero": numero, **totales}

        numero = self.numero_siguiente(vista=False)
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO quotes(numero, fecha, fecha_vencimiento, cliente_id, "
                "cliente_nombre, cliente_doc, cliente_tel, cliente_dir, cliente_correo, "
                "subtotal, descuento_valor, descuento_pct, impuesto_valor, total, "
                "estado, observaciones, condiciones_comerciales, usuario, creado, actualizado) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (numero, fecha, vencimiento, datos.get("cliente_id"),
                 datos["cliente_nombre"].strip(), datos.get("cliente_doc", ""),
                 datos.get("cliente_tel", ""), datos.get("cliente_dir", ""),
                 datos.get("cliente_correo", ""), totales["subtotal"],
                 totales["descuento_valor"], totales["descuento_pct"],
                 totales["impuesto_valor"], totales["total"], estado,
                 datos.get("observaciones", ""),
                 datos.get("condiciones_comerciales", ""), usuario, ahora(), ahora()))
            nuevo_id = cur.lastrowid
            self._insertar_items(nuevo_id, lineas)
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise
        Seguridad(self.bd).registrar(
            usuario, "Creacion de cotizacion", "COTIZACIONES",
            f"{numero} por {CONFIG.formatear_moneda(totales['total'])}")
        return {"id": nuevo_id, "numero": numero, **totales}

    def _insertar_items(self, cotizacion_id: int, lineas: list) -> None:
        for l in lineas:
            self.bd.ejecutar(
                "INSERT INTO quote_items(cotizacion_id, producto_id, codigo_barras, "
                "descripcion, unidad, cantidad, precio_unitario, descuento_pct, "
                "impuesto_tarifa, subtotal, impuesto_valor, total, costo_unitario) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cotizacion_id, int(l["producto_id"]), l.get("codigo_barras", ""),
                 l["descripcion"], l.get("unidad", "Unidad"), float(l["cantidad"]),
                 float(l["precio_unitario"]), float(l.get("descuento_pct", 0)),
                 float(l.get("impuesto_tarifa", 0)), float(l["subtotal"]),
                 float(l.get("impuesto_valor", 0)), float(l["total"]),
                 float(l.get("costo_unitario", 0))))

    def cambiar_estado(self, cotizacion_id: int, nuevo_estado: str, usuario: str) -> None:
        if nuevo_estado not in ESTADOS_COTIZACION:
            raise ErrorDatos(f"Estado invalido: {nuevo_estado}")
        cot = self.obtener(cotizacion_id)
        if not cot:
            raise ErrorDatos("La cotizacion no existe.")
        if cot["estado"] == "Convertida en venta":
            raise ErrorDatos("La cotizacion ya fue convertida en venta y no puede cambiar de estado.")
        self.bd.ejecutar(
            "UPDATE quotes SET estado=?, actualizado=? WHERE id=?",
            (nuevo_estado, ahora(), cotizacion_id))
        Seguridad(self.bd).registrar(
            usuario, "Cambio estado cotizacion", "COTIZACIONES",
            f"{cot['numero']} -> {nuevo_estado}")

    def convertir_a_venta(self, cotizacion_id: int, usuario: str,
                          forma_pago: str = "Efectivo",
                          pagos: Optional[list] = None) -> dict:
        """Convierte una cotizacion en venta sin duplicar y descontando stock al confirmar."""
        cot = self.obtener(cotizacion_id)
        if not cot:
            raise ErrorDatos("La cotizacion no existe.")
        if cot["estado"] == "Convertida en venta" or cot.get("factura_id"):
            raise ErrorDatos("Esta cotizacion ya fue convertida en venta anteriormente.")
        if cot["estado"] in ("Anulada", "Rechazada", "Vencida"):
            raise ErrorDatos(
                f"No se puede convertir una cotizacion en estado '{cot['estado']}'.")
        if not cot.get("detalle"):
            raise ErrorDatos("La cotizacion no tiene productos para facturar.")
        if self.ventas is None:
            from servicios import Ventas
            self.ventas = Ventas(self.bd, self.inv)

        # Validar existencias antes de convertir
        permitir_neg = CONFIG.booleano("permitir_stock_negativo")
        lineas_venta = []
        for item in cot["detalle"]:
            prod = self.bd.uno("SELECT * FROM productos WHERE id=?", (item["producto_id"],))
            if not prod:
                raise ErrorDatos(f"El producto '{item['descripcion']}' ya no existe.")
            if not permitir_neg and float(prod["stock"]) < float(item["cantidad"]):
                raise ErrorStock(
                    f"Stock insuficiente para '{prod['nombre']}'. "
                    f"Disponible: {prod['stock']} - requerido: {item['cantidad']}.")
            linea = self.calcular_linea(
                prod, item["cantidad"], item["descuento_pct"],
                precio_unitario=item["precio_unitario"])
            lineas_venta.append(linea)

        datos_venta = {
            "cliente_id": cot.get("cliente_id"),
            "cliente_nombre": cot["cliente_nombre"],
            "cliente_doc": cot.get("cliente_doc", ""),
            "cliente_tel": cot.get("cliente_tel", ""),
            "cliente_dir": cot.get("cliente_dir", ""),
            "cliente_correo": cot.get("cliente_correo", ""),
            "descuento_pct": cot.get("descuento_pct", 0),
            "forma_pago": forma_pago,
            "pagos": pagos,
            "cotizacion_id": cotizacion_id,
            "observaciones": (cot.get("observaciones") or "").strip()
            + f" (Convertida desde cotizacion {cot['numero']})",
        }
        factura = self.ventas.guardar_factura(datos_venta, lineas_venta, usuario)
        self.bd.ejecutar(
            "UPDATE quotes SET estado='Convertida en venta', factura_id=?, actualizado=? "
            "WHERE id=?",
            (factura["id"], ahora(), cotizacion_id))
        Seguridad(self.bd).registrar(
            usuario, "Conversion de cotizacion a venta", "COTIZACIONES",
            f"{cot['numero']} -> {factura['numero']}")
        return factura

    # -------------------------------------------------------------- consultas
    def actualizar_vencidas(self) -> int:
        cur = self.bd.ejecutar(
            "UPDATE quotes SET estado='Vencida', actualizado=? "
            "WHERE estado IN ('Borrador', 'Pendiente', 'Enviada') "
            "AND date(fecha_vencimiento) < date(?)",
            (ahora(), hoy()))
        return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0

    def listar(self, filtro: str = "", estado: str = "Todos",
               desde: str = "", hasta: str = "", limite: int = 400) -> list:
        self.actualizar_vencidas()
        sql = "SELECT * FROM quotes WHERE 1=1"
        params: list = []
        if estado and estado != "Todos":
            sql += " AND estado=?"
            params.append(estado)
        if desde:
            sql += " AND date(fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(fecha) <= date(?)"
            params.append(hasta)
        if filtro:
            sql += " AND (numero LIKE ? OR cliente_nombre LIKE ? OR cliente_doc LIKE ?)"
            params += [f"%{filtro}%"] * 3
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)

    def obtener(self, cotizacion_id: int) -> Optional[dict]:
        cot = self.bd.uno("SELECT * FROM quotes WHERE id=?", (cotizacion_id,))
        if not cot:
            return None
        cot["detalle"] = self.bd.todos(
            "SELECT * FROM quote_items WHERE cotizacion_id=? ORDER BY id",
            (cotizacion_id,))
        cot["es_cotizacion"] = True
        return cot

    def resumen_tablero(self) -> dict:
        self.actualizar_vencidas()
        pendientes = int(self.bd.escalar(
            "SELECT COUNT(*) FROM quotes WHERE estado IN ('Pendiente', 'Enviada', 'Borrador')",
            (), 0))
        aceptadas = int(self.bd.escalar(
            "SELECT COUNT(*) FROM quotes WHERE estado='Aceptada'", (), 0))
        valor_total = float(self.bd.escalar(
            "SELECT COALESCE(SUM(total), 0) FROM quotes "
            "WHERE estado NOT IN ('Anulada', 'Rechazada', 'Vencida')", (), 0.0))
        return {
            "pendientes": pendientes,
            "aceptadas": aceptadas,
            "valor_total": valor_total,
        }
