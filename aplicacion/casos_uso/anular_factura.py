# -*- coding: utf-8 -*-
"""
Caso de uso: anular una factura.

Devuelve la mercancia al inventario y marca la factura como anulada. Nunca se
borra: la numeracion y el historial quedan intactos.
"""
from __future__ import annotations

from dataclasses import dataclass

from dominio.errores import ErrorEstadoInvalido, ErrorNoEncontrado


@dataclass
class ComandoAnularFactura:
    factura_id: int
    motivo: str = ""


def validar_motivo(motivo: str) -> None:
    """La anulacion siempre exige un motivo."""
    if not motivo or not motivo.strip():
        raise ErrorEstadoInvalido(
            "Debe indicar el motivo de la anulacion de la factura.")


class AnularFactura:
    """Devuelve la mercancia y marca la factura como anulada."""

    def __init__(self, facturas, movimientos, unidad=None, bitacora=None):
        self.facturas = facturas
        self.movimientos = movimientos
        self.unidad = unidad
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoAnularFactura, usuario: str = "") -> None:
        validar_motivo(comando.motivo)
        factura = self._obtener(comando.factura_id)
        factura.exigir_no_anulada()
        self._iniciar()
        try:
            self._devolver(factura, comando.motivo, usuario)
            self.facturas.marcar_anulada(factura.id, comando.motivo)
            self._confirmar()
        except Exception:
            self._revertir()
            raise
        self._anotar(factura, comando.motivo, usuario)

    def _obtener(self, factura_id: int):
        factura = self.facturas.obtener(factura_id)
        if factura is None:
            raise ErrorNoEncontrado("La factura " + str(factura_id) + " no existe.")
        return factura

    def _devolver(self, factura, motivo: str, usuario: str) -> None:
        for linea in factura.lineas:
            self.movimientos.registrar_entrada(
                producto_id=linea.producto_id, cantidad=linea.cantidad,
                costo=linea.costo_unitario, tipo="DEVOLUCION",
                referencia="Anulacion factura " + str(factura.numero),
                origen="ANULACION", usuario=usuario,
                observacion=motivo or "Anulacion de factura")

    def _iniciar(self) -> None:
        if self.unidad is not None:
            self.unidad.iniciar()

    def _confirmar(self) -> None:
        if self.unidad is not None:
            self.unidad.confirmar()

    def _revertir(self) -> None:
        if self.unidad is not None:
            self.unidad.revertir()

    def _anotar(self, factura, motivo: str, usuario: str) -> None:
        if self.bitacora is None:
            return
        self.bitacora.registrar(usuario, "Factura anulada", "FACTURACION",
                                str(factura.numero) + " - " + motivo)
