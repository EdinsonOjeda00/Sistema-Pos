# -*- coding: utf-8 -*-
"""
Caso de uso: emitir una factura de venta.

Verifica existencias, asigna numero, guarda la factura, descuenta el inventario
y deja la bitacora, todo en una sola transaccion: no puede existir una factura
sin su movimiento de inventario.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from dominio.errores import ErrorValidacion
from dominio.facturas import DatosCliente, Factura

SERIE_FACTURA = "factura"


@dataclass
class ComandoEmitirFactura:
    """Datos necesarios para emitir una factura."""

    cliente: DatosCliente
    lineas: list = field(default_factory=list)
    descuento_global: float = 0.0
    forma_pago: str = "Efectivo"
    observaciones: str = ""
    fecha: Optional[datetime] = None


class EmitirFactura:
    """Emite una factura y descuenta el inventario."""

    def __init__(self, productos, facturas, movimientos, consecutivos,
                 unidad=None, bitacora=None):
        self.productos = productos
        self.facturas = facturas
        self.movimientos = movimientos
        self.consecutivos = consecutivos
        self.unidad = unidad
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoEmitirFactura, usuario: str = "") -> Factura:
        factura = self._armar(comando, usuario)
        factura.validar()
        self._verificar_existencias(factura)
        self._iniciar()
        try:
            self.facturas.guardar(factura)
            self._descontar(factura, usuario)
            self._confirmar()
        except Exception:
            self._revertir()
            raise
        self._anotar(factura, usuario)
        return factura

    def _armar(self, comando, usuario) -> Factura:
        return Factura(
            numero=self.consecutivos.numero_formateado(SERIE_FACTURA),
            cliente=comando.cliente,
            lineas=comando.lineas,
            fecha=comando.fecha or datetime.now(),
            forma_pago=comando.forma_pago,
            estado="Credito" if comando.forma_pago == "Credito" else "Pagada",
            observaciones=comando.observaciones,
            usuario=usuario,
            descuento_global=comando.descuento_global)

    def _verificar_existencias(self, factura: Factura) -> None:
        productos = {}
        for linea in factura.lineas:
            producto = self.productos.obtener(linea.producto_id)
            if producto is None:
                raise ErrorValidacion("El producto '" + linea.descripcion
                                      + "' ya no existe en el catalogo.")
            productos[linea.producto_id] = producto
        factura.verificar_existencias(productos)

    def _descontar(self, factura: Factura, usuario: str) -> None:
        for linea in factura.lineas:
            self.movimientos.registrar_salida(
                producto_id=linea.producto_id, cantidad=linea.cantidad,
                costo=linea.costo_unitario,
                referencia="Factura " + str(factura.numero), origen="VENTA",
                usuario=usuario,
                observacion="Venta factura " + str(factura.numero))

    def _iniciar(self) -> None:
        if self.unidad is not None:
            self.unidad.iniciar()

    def _confirmar(self) -> None:
        if self.unidad is not None:
            self.unidad.confirmar()

    def _revertir(self) -> None:
        if self.unidad is not None:
            self.unidad.revertir()

    def _anotar(self, factura: Factura, usuario: str) -> None:
        if self.bitacora is None:
            return
        totales = factura.totales
        self.bitacora.registrar(usuario, "Factura emitida", "FACTURACION",
                                str(factura.numero) + " - " + factura.cliente.nombre
                                + " - " + f"{totales.total.valor:.2f}")
