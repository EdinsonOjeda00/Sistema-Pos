# -*- coding: utf-8 -*-
"""
Repositorio de numeracion de documentos.

Garantiza que dos facturas no puedan llevar el mismo numero: la serie se
reserva en la misma transaccion en que se guarda la factura.
"""
from __future__ import annotations

PREFIJOS = {"factura": "FV", "compra": "FC"}


class RepositorioConsecutivosSqlite:
    """Reserva y formatea la numeracion de facturas y compras."""

    def __init__(self, conexion):
        self.conexion = conexion

    def siguiente(self, serie: str) -> int:
        self.conexion.cnx.execute(
            "INSERT INTO consecutivos(nombre, valor) VALUES(?, 1) "
            "ON CONFLICT(nombre) DO UPDATE SET valor = valor + 1", (serie,))
        return int(self.valor_actual(serie))

    def valor_actual(self, serie: str) -> int:
        return int(self.conexion.escalar(
            "SELECT valor FROM consecutivos WHERE nombre=?", (serie,), 0))

    def numero_formateado(self, serie: str) -> str:
        """Reserva la serie y devuelve el numero con su prefijo."""
        return self.formatear(self.siguiente(serie), serie)

    def reservar(self, serie: str) -> str:
        """Alias de numero_formateado, para que el nombre sea explicito."""
        return self.numero_formateado(serie)

    @staticmethod
    def formatear(valor: int, serie: str = "factura") -> str:
        return PREFIJOS.get(serie, "DOC") + "-" + str(int(valor)).zfill(6)
