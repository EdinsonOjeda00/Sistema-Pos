# -*- coding: utf-8 -*-
"""Repositorio de compras sobre SQLite."""
from __future__ import annotations

from datetime import datetime


class RepositorioComprasSqlite:
    """Guarda la cabecera y el detalle de cada compra."""

    def __init__(self, conexion):
        self.conexion = conexion

    def guardar(self, comando, numero: str, usuario: str = "") -> int:
        fecha = (comando.fecha or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
        subtotal = sum(l.cantidad * l.costo_unitario for l in comando.lineas)
        cursor = self.conexion.ejecutar(
            "INSERT INTO compras(numero, fecha, proveedor_id, proveedor_nombre, "
            "factura_proveedor, subtotal, impuesto_valor, total, forma_pago, estado, "
            "observaciones, usuario, creado) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (numero, fecha, comando.proveedor_id, comando.proveedor_nombre,
             comando.factura_proveedor, subtotal, 0.0, subtotal, comando.forma_pago,
             "Recibida", comando.observaciones, usuario,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        compra_id = cursor.lastrowid
        for linea in comando.lineas:
            self.conexion.ejecutar(
                "INSERT INTO compra_detalle(compra_id, producto_id, codigo_barras, "
                "descripcion, cantidad, costo_unitario, total) VALUES(?,?,?,?,?,?,?)",
                (compra_id, linea.producto_id, linea.codigo_barras,
                 linea.descripcion, linea.cantidad, linea.costo_unitario,
                 linea.cantidad * linea.costo_unitario))
        return compra_id

    def obtener(self, compra_id: int):
        fila = self.conexion.consultar_uno("SELECT * FROM compras WHERE id=?",
                                           (compra_id,))
        if not fila:
            return None
        fila["detalle"] = self.conexion.consultar(
            "SELECT * FROM compra_detalle WHERE compra_id=? ORDER BY id", (compra_id,))
        return fila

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
            sql += (" AND (numero LIKE ? OR proveedor_nombre LIKE ?"
                    " OR factura_proveedor LIKE ?)")
            params += ["%" + filtro + "%"] * 3
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.conexion.consultar(sql, params)
