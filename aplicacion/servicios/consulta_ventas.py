# -*- coding: utf-8 -*-
"""
Servicio de consulta de ventas.

Devuelve indicadores ya calculados, para que la interfaz no arme SQL ni sume
importes por su cuenta. Los totales salen de la factura guardada, que es la
que ya aplico descuentos e impuestos al emitirse.
"""
from __future__ import annotations

from typing import Optional


class ConsultaVentas:
    """Resumenes de venta para el tablero y los reportes."""

    def __init__(self, facturas):
        self.facturas = facturas
        self.conexion = facturas.conexion

    # ------------------------------------------------------------ resumen
    def resumen_periodo(self, desde: str, hasta: str) -> dict:
        """Facturas, total, impuesto, descuento, utilidad y unidades del periodo."""
        fila = self.conexion.consultar_uno(
            "SELECT COUNT(*) AS facturas, COALESCE(SUM(total),0) AS total, "
            "COALESCE(SUM(impuesto_valor),0) AS impuesto, "
            "COALESCE(SUM(descuento_valor),0) AS descuento, "
            "COALESCE(SUM(utilidad),0) AS utilidad, "
            "COALESCE(SUM(costo_total),0) AS costo "
            "FROM facturas WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?)",
            (desde, hasta)) or {}
        unidades = float(self.conexion.escalar(
            "SELECT COALESCE(SUM(d.cantidad),0) FROM factura_detalle d "
            "JOIN facturas f ON f.id = d.factura_id "
            "WHERE f.anulada=0 AND date(f.fecha) BETWEEN date(?) AND date(?)",
            (desde, hasta), 0.0))
        facturas = int(fila.get("facturas") or 0)
        fila["facturas"] = facturas
        fila["unidades"] = unidades
        fila["ticket_promedio"] = (
            float(fila.get("total") or 0) / facturas) if facturas else 0.0
        return fila

    # -------------------------------------------------------- por periodo
    def ventas_por_dia(self, desde: str, hasta: str) -> list:
        return self.conexion.consultar(
            "SELECT date(fecha) AS dia, COUNT(*) AS facturas, SUM(total) AS total, "
            "SUM(utilidad) AS utilidad FROM facturas "
            "WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?) "
            "GROUP BY date(fecha) ORDER BY dia", (desde, hasta))

    def ventas_por_semana(self, desde: str, hasta: str) -> list:
        return self.conexion.consultar(
            "SELECT strftime('%Y-W%W', fecha) AS semana, COUNT(*) AS facturas, "
            "SUM(total) AS total, SUM(utilidad) AS utilidad FROM facturas "
            "WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?) "
            "GROUP BY semana ORDER BY semana", (desde, hasta))

    def ventas_por_mes(self, desde: str, hasta: str) -> list:
        return self.conexion.consultar(
            "SELECT strftime('%Y-%m', fecha) AS mes, COUNT(*) AS facturas, "
            "SUM(total) AS total, SUM(utilidad) AS utilidad FROM facturas "
            "WHERE anulada=0 AND date(fecha) BETWEEN date(?) AND date(?) "
            "GROUP BY mes ORDER BY mes", (desde, hasta))

    # ------------------------------------------------------------ listado
    def listar(self, desde: str = "", hasta: str = "", filtro: str = "",
               cliente_id: Optional[int] = None, limite: int = 500,
               incluir_anuladas: bool = True) -> list:
        """Facturas en filas planas, para las tablas de la interfaz."""
        return self.conexion.consultar(
            "SELECT * FROM facturas ORDER BY id DESC LIMIT ?", (limite,))

    def contar(self) -> int:
        return int(self.conexion.escalar(
            "SELECT COUNT(*) FROM facturas WHERE anulada=0", (), 0))
