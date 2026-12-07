# -*- coding: utf-8 -*-
"""Caso de uso: registrar una compra y recibir la mercancia."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorValidacion

SERIE_COMPRA = "compra"


@dataclass
class ComandoRegistrarCompra:
    proveedor_id: Optional[int]
    proveedor_nombre: str
    lineas: list = field(default_factory=list)
    factura_proveedor: str = ""
    fecha: Optional[datetime] = None
    forma_pago: str = "Efectivo"
    observaciones: str = ""


class RegistrarCompra:
    """Aplica la entrada al inventario y actualiza el ultimo costo."""

    def __init__(self, productos, compras, movimientos, consecutivos,
                 unidad=None, bitacora=None):
        self.productos = productos
        self.compras = compras
        self.movimientos = movimientos
        self.consecutivos = consecutivos
        self.unidad = unidad
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoRegistrarCompra, usuario: str = "") -> dict:
        self._validar(comando)
        self._iniciar()
        try:
            numero = self.consecutivos.formatear(
                self.consecutivos.siguiente(SERIE_COMPRA), SERIE_COMPRA)
            compra_id = self.compras.guardar(comando, numero, usuario)
            self._recibir(comando, numero, compra_id, usuario)
            self._confirmar()
        except Exception:
            self._revertir()
            raise
        self._anotar(comando, numero, usuario)
        return {"compra_id": compra_id, "numero": numero}

    def _validar(self, comando) -> None:
        if not comando.lineas:
            raise ErrorValidacion("La compra no tiene productos.")
        if not comando.proveedor_nombre:
            raise ErrorValidacion("Debe indicar el proveedor de la compra.")
        for linea in comando.lineas:
            if linea.cantidad <= 0:
                raise ErrorValidacion("La cantidad de '" + linea.descripcion
                                      + "' debe ser mayor que cero.")

    def _recibir(self, comando, numero: str, compra_id: int, usuario: str) -> None:
        for linea in comando.lineas:
            self.movimientos.registrar_entrada(
                producto_id=linea.producto_id, cantidad=linea.cantidad,
                costo=Dinero.desde(linea.costo_unitario), tipo="ENTRADA",
                referencia="Compra " + str(numero), origen="COMPRA",
                origen_id=compra_id, usuario=usuario,
                observacion="Compra a " + comando.proveedor_nombre)
            if linea.actualizar_costo:
                self.productos.actualizar_costo(linea.producto_id,
                                                Dinero.desde(linea.costo_unitario))

    def _iniciar(self) -> None:
        if self.unidad is not None:
            self.unidad.iniciar()

    def _confirmar(self) -> None:
        if self.unidad is not None:
            self.unidad.confirmar()

    def _revertir(self) -> None:
        if self.unidad is not None:
            self.unidad.revertir()

    def _anotar(self, comando, numero: str, usuario: str) -> None:
        if self.bitacora is None:
            return
        self.bitacora.registrar(usuario, "Compra registrada", "COMPRAS",
                                str(numero) + " - " + comando.proveedor_nombre
                                + " - " + str(len(comando.lineas)) + " productos")
