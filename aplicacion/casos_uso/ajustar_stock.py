# -*- coding: utf-8 -*-
"""
Caso de uso: ajustar las existencias a un valor contado.

Se usa tras una toma fisica. Registra la diferencia como movimiento AJUSTE,
nunca sobrescribiendo el stock en silencio.
"""
from __future__ import annotations

from dataclasses import dataclass

from dominio.dinero import Dinero
from dominio.errores import ErrorNoEncontrado, ErrorValidacion


@dataclass
class ComandoAjustarStock:
    producto_id: int
    cantidad_contada: float
    motivo: str = ""


class AjustarStock:
    """Registra la diferencia entre lo contado y lo que dice el sistema."""

    def __init__(self, productos, movimientos, bitacora=None):
        self.productos = productos
        self.movimientos = movimientos
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoAjustarStock, usuario: str = "") -> float:
        if not comando.motivo or not comando.motivo.strip():
            raise ErrorValidacion("Debe indicar el motivo del ajuste de inventario.")
        producto = self.productos.obtener(comando.producto_id)
        if producto is None:
            raise ErrorNoEncontrado("El producto " + str(comando.producto_id)
                                    + " no existe.")
        diferencia = comando.cantidad_contada - producto.stock
        if abs(diferencia) < 0.0001:
            return producto.stock
        self.movimientos.registrar_ajuste(
            producto_id=producto.id, diferencia=diferencia,
            costo=Dinero.desde(producto.costo.valor),
            referencia="Ajuste de inventario", usuario=usuario,
            observacion=comando.motivo)
        self._anotar(producto, diferencia, comando.motivo, usuario)
        return self.productos.obtener(producto.id).stock

    def _anotar(self, producto, diferencia, motivo, usuario) -> None:
        if self.bitacora is None:
            return
        self.bitacora.registrar(usuario, "Ajuste de inventario", "INVENTARIO",
                                producto.nombre + " - diferencia "
                                + f"{diferencia:+.2f}" + " - " + motivo)
