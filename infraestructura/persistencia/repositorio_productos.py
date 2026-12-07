# -*- coding: utf-8 -*-
"""Repositorio de productos sobre SQLite."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.productos import Producto
from infraestructura.persistencia.mapeadores import (producto_a_columnas,
                                                     producto_desde_fila)


def marca_tiempo() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class RepositorioProductosSqlite:
    """Lee y escribe productos. Implementa el puerto del dominio."""

    def __init__(self, conexion):
        self.conexion = conexion

    def guardar(self, producto: Producto) -> Producto:
        columnas = producto_a_columnas(producto)
        if producto.id:
            asignaciones = ", ".join(c + "=?" for c in columnas)
            self.conexion.ejecutar(
                "UPDATE productos SET " + asignaciones + ", actualizado=? WHERE id=?",
                list(columnas.values()) + [marca_tiempo(), producto.id])
            return self.obtener(producto.id)
        columnas["creado"] = marca_tiempo()
        nombres = ", ".join(columnas)
        marcas = ", ".join("?" for _ in columnas)
        cursor = self.conexion.ejecutar(
            "INSERT INTO productos(" + nombres + ") VALUES(" + marcas + ")",
            list(columnas.values()))
        return self.obtener(cursor.lastrowid)

    def actualizar_stock(self, producto_id: int, nuevo_stock: float) -> None:
        self.conexion.ejecutar(
            "UPDATE productos SET stock=?, actualizado=? WHERE id=?",
            (nuevo_stock, marca_tiempo(), producto_id))

    def actualizar_costo(self, producto_id: int, costo: Dinero) -> None:
        self.conexion.ejecutar(
            "UPDATE productos SET costo=?, actualizado=? WHERE id=?",
            (costo.valor, marca_tiempo(), producto_id))

    def desactivar(self, producto_id: int) -> None:
        self.conexion.ejecutar("UPDATE productos SET activo=0 WHERE id=?",
                               (producto_id,))

    def reactivar(self, producto_id: int) -> None:
        self.conexion.ejecutar("UPDATE productos SET activo=1 WHERE id=?",
                               (producto_id,))

    def eliminar(self, producto_id: int) -> None:
        self.conexion.ejecutar("DELETE FROM movimientos WHERE producto_id=?",
                               (producto_id,))
        self.conexion.ejecutar("DELETE FROM productos WHERE id=?", (producto_id,))

    def obtener(self, producto_id: int) -> Optional[Producto]:
        fila = self.conexion.consultar_uno("SELECT * FROM productos WHERE id=?",
                                           (producto_id,))
        return producto_desde_fila(fila) if fila else None

    def buscar_por_codigo(self, codigo: str) -> Optional[Producto]:
        if not codigo:
            return None
        codigo = codigo.strip()
        fila = self.conexion.consultar_uno(
            "SELECT * FROM productos WHERE codigo_barras=? "
            "OR (codigo_interno IS NOT NULL AND codigo_interno=?) LIMIT 1",
            (codigo, codigo))
        return producto_desde_fila(fila) if fila else None

    def listar(self, filtro: str = "", categoria: str = "",
               solo_activos: bool = True) -> list:
        sql = "SELECT * FROM productos WHERE 1=1"
        params: list = []
        if solo_activos:
            sql += " AND activo=1"
        if filtro:
            sql += (" AND (nombre LIKE ? OR codigo_barras LIKE ? OR referencia LIKE ?"
                    " OR marca LIKE ? OR descripcion LIKE ?)")
            params += ["%" + filtro + "%"] * 5
        if categoria and categoria not in ("", "Todas"):
            sql += " AND categoria=?"
            params.append(categoria)
        sql += " ORDER BY nombre COLLATE NOCASE"
        return [producto_desde_fila(f) for f in self.conexion.consultar(sql, params)]

    def existe_codigo(self, codigo: str, excepto_id: Optional[int] = None) -> bool:
        if excepto_id:
            encontrado = self.conexion.consultar_uno(
                "SELECT id FROM productos WHERE codigo_barras=? AND id<>?",
                (codigo, excepto_id))
        else:
            encontrado = self.conexion.consultar_uno(
                "SELECT id FROM productos WHERE codigo_barras=?", (codigo,))
        return encontrado is not None

    def categorias(self) -> list:
        filas = self.conexion.consultar(
            "SELECT DISTINCT categoria FROM productos WHERE categoria<>'' "
            "ORDER BY categoria COLLATE NOCASE")
        return [f["categoria"] for f in filas]

    def marcas(self) -> list:
        filas = self.conexion.consultar(
            "SELECT DISTINCT marca FROM productos WHERE marca<>'' "
            "ORDER BY marca COLLATE NOCASE")
        return [f["marca"] for f in filas]

    def tiene_historial(self, producto_id: int) -> bool:
        total = self.conexion.escalar(
            "SELECT (SELECT COUNT(*) FROM factura_detalle WHERE producto_id=?) + "
            "(SELECT COUNT(*) FROM compra_detalle WHERE producto_id=?) + "
            "(SELECT COUNT(*) FROM movimientos WHERE producto_id=? "
            " AND origen NOT IN ('INVENTARIO'))",
            (producto_id, producto_id, producto_id), 0)
        return bool(total)
