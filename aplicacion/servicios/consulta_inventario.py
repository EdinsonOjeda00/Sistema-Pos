# -*- coding: utf-8 -*-
"""
Servicio de consulta de inventario.

La interfaz no arma SQL ni conoce la base: pide indicadores ya calculados.
Los repositorios vienen por el contenedor, de modo que este servicio no sabe
si los datos viven en SQLite o en otro motor.
"""
from __future__ import annotations

from typing import Optional


class ConsultaInventario:
    """Indicadores del inventario para los tableros y reportes."""

    def __init__(self, productos, movimientos):
        self.productos = productos
        # Ojo: no puede llamarse self.movimientos, porque esta clase define un
        # metodo con ese nombre y el atributo quedaria pisado por el metodo.
        self.repo_movimientos = movimientos

    # ------------------------------------------------------------ catalogo
    def total_productos(self) -> int:
        """Productos activos en el catalogo."""
        return int(self.productos.conexion.escalar(
            "SELECT COUNT(*) FROM productos WHERE activo=1", (), 0))

    def categorias(self) -> list:
        return self.productos.categorias()

    def marcas(self) -> list:
        return self.productos.marcas()

    def listar(self, filtro: str = "", categoria: str = "") -> list:
        """Productos como diccionarios, para las tablas de la interfaz."""
        return [self._a_dict(p) for p in self.productos.listar(filtro, categoria)]

    # ------------------------------------------------------------ alertas
    def stock_bajo(self) -> list:
        """Activos con existencia por debajo del minimo, sin agotarse."""
        return self.productos.conexion.consultar(
            "SELECT * FROM productos WHERE activo=1 AND stock>0 "
            "AND stock<=stock_minimo ORDER BY stock ASC")

    def agotados(self) -> list:
        """Activos sin existencias."""
        return self.productos.conexion.consultar(
            "SELECT * FROM productos WHERE activo=1 AND stock<=0 "
            "ORDER BY nombre COLLATE NOCASE")

    # ------------------------------------------------------------ valores
    def total_unidades(self) -> float:
        return float(self.repo_movimientos.total_unidades())

    def valor_inventario(self, criterio: str = "costo") -> float:
        columna = "precio_venta" if criterio == "venta" else "costo"
        return float(self.productos.conexion.escalar(
            "SELECT SUM(stock * " + columna + ") FROM productos WHERE activo=1",
            (), 0.0))

    # -------------------------------------------------------- movimientos
    def movimientos(self, producto_id: Optional[int] = None, limite: int = 300,
                    tipo: str = "", desde: str = "", hasta: str = "") -> list:
        """Movimientos con el nombre y el codigo del producto ya resueltos."""
        return self.productos.conexion.consultar(
            "SELECT m.*, p.nombre AS producto, p.codigo_barras FROM movimientos m "
            "JOIN productos p ON p.id = m.producto_id ORDER BY m.id DESC LIMIT ?",
            (limite,))

    @staticmethod
    def _a_dict(producto) -> dict:
        return {
            "id": producto.id,
            "codigo_barras": producto.codigo_barras,
            "nombre": producto.nombre,
            "descripcion": producto.descripcion,
            "categoria": producto.categoria,
            "marca": producto.marca,
            "referencia": producto.referencia,
            "unidad": producto.unidad,
            "costo": producto.costo.valor,
            "precio_venta": producto.precio_venta.valor,
            "impuesto_tarifa": producto.impuesto_tarifa,
            "stock": producto.stock,
            "stock_minimo": producto.stock_minimo,
            "ubicacion": producto.ubicacion,
            "proveedor_id": producto.proveedor_id,
        }
