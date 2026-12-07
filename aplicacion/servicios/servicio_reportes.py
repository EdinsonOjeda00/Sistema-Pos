# -*- coding: utf-8 -*-
"""
Servicio de reportes.

Arma los resumenes que piden el tablero y el modulo de reportes: ventas del
periodo, compras, alertas de existencias y listado de clientes. La interfaz
recibe los datos ya calculados y solo los presenta.
"""
from __future__ import annotations


class ServicioReportes:
    """Resumenes de negocio para el tablero y los reportes."""

    def __init__(self, consulta_ventas, consulta_inventario, compras=None,
                 terceros=None):
        self.ventas = consulta_ventas
        self.inventario = consulta_inventario
        self.compras = compras
        self.terceros = terceros

    # ------------------------------------------------------------ compras
    def resumen_compras(self, desde: str, hasta: str) -> dict:
        """Compras del periodo. Sin repositorio devuelve el periodo en cero."""
        if self.compras is None:
            return {"compras": 0, "total": 0.0}
        conexion = self.compras.conexion
        fila = conexion.consultar_uno(
            "SELECT COUNT(*) AS compras, COALESCE(SUM(total),0) AS total "
            "FROM compras WHERE date(fecha) BETWEEN date(?) AND date(?)",
            (desde, hasta)) or {}
        fila["compras"] = int(fila.get("compras") or 0)
        fila["total"] = float(fila.get("total") or 0)
        return fila

    # ---------------------------------------------------------- terceros
    def listar_clientes(self, filtro: str = "") -> list:
        """Clientes como filas planas, para las tablas de la interfaz."""
        if self.terceros is None:
            return []
        conexion = self.terceros.conexion
        if filtro:
            return conexion.consultar(
                "SELECT * FROM clientes WHERE nombre LIKE ? OR identificacion LIKE ? "
                "ORDER BY nombre COLLATE NOCASE", (f"%{filtro}%", f"%{filtro}%"))
        return conexion.consultar(
            "SELECT * FROM clientes ORDER BY nombre COLLATE NOCASE")

    def contar_clientes(self) -> int:
        if self.terceros is None:
            return 0
        return int(self.terceros.conexion.escalar(
            "SELECT COUNT(*) FROM clientes", (), 0))

    # ----------------------------------------------------------- tablero
    def resumen_tablero(self, dia: str, mes_desde: str) -> dict:
        """Todo lo que necesita el tablero en una sola llamada."""
        resumen_dia = self.ventas.resumen_periodo(dia, dia)
        resumen_mes = self.ventas.resumen_periodo(mes_desde, dia)
        return {
            "dia": resumen_dia,
            "mes": resumen_mes,
            "compras_mes": self.resumen_compras(mes_desde, dia),
            "bajas": self.inventario.stock_bajo(),
            "agotados": self.inventario.agotados(),
            "clientes": self.contar_clientes(),
        }
