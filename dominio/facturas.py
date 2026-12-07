# -*- coding: utf-8 -*-
"""
Entidades de facturacion: LineaFactura, TotalesFactura y Factura.

Aqui viven los calculos: cantidad por precio, descuentos, impuestos y total.
La interfaz solo muestra el resultado; el repositorio solo lo guarda.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import (ErrorEstadoInvalido, ErrorStockInsuficiente,
                             ErrorValidacion)

FORMAS_PAGO = ("Efectivo", "Transferencia", "Tarjeta", "Credito", "Otro")
ESTADOS_FACTURA = ("Pagada", "Credito", "Anulada")


@dataclass
class LineaFactura:
    """Un producto dentro de una factura, con cantidad y descuento."""

    producto_id: int
    codigo_barras: str
    descripcion: str
    cantidad: float
    precio_unitario: Dinero
    descuento_porcentaje: float = 0.0
    impuesto_tarifa: float = 0.0
    costo_unitario: Dinero = field(default_factory=Dinero.cero)
    unidad: str = "Unidad"

    @property
    def subtotal_bruto(self) -> Dinero:
        return self.precio_unitario * self.cantidad

    @property
    def valor_descuento(self) -> Dinero:
        return self.subtotal_bruto.porcentaje(self.descuento_porcentaje)

    @property
    def base_gravable(self) -> Dinero:
        return self.subtotal_bruto - self.valor_descuento

    @property
    def valor_impuesto(self) -> Dinero:
        return self.base_gravable.porcentaje(self.impuesto_tarifa)

    @property
    def total(self) -> Dinero:
        return self.base_gravable + self.valor_impuesto

    @property
    def costo_total(self) -> Dinero:
        return self.costo_unitario * self.cantidad

    def validar(self) -> None:
        if self.cantidad <= 0:
            raise ErrorValidacion("La cantidad de '" + self.descripcion
                                  + "' debe ser mayor que cero.")
        if not 0 <= self.descuento_porcentaje <= 100:
            raise ErrorValidacion("El descuento de '" + self.descripcion
                                  + "' debe estar entre 0 y 100 %.")


@dataclass
class TotalesFactura:
    """Resumen de importes de una factura."""

    subtotal: Dinero
    descuento: Dinero
    descuento_porcentaje: float
    impuesto: Dinero
    impuesto_tarifa: float
    total: Dinero
    costo: Dinero
    unidades: float
    cantidad_lineas: int

    @property
    def utilidad(self) -> Dinero:
        return self.total - self.impuesto - self.costo

    @property
    def margen_porcentaje(self) -> float:
        base = self.total.valor - self.impuesto.valor
        if base <= 0:
            return 0.0
        return round(self.utilidad.valor / base * 100.0, 2)


class CalculadoraFactura:
    """Calcula los totales de un conjunto de lineas. Sin estado."""

    @staticmethod
    def totalizar(lineas: list, descuento_global_porcentaje: float = 0.0) -> TotalesFactura:
        if not lineas:
            cero = Dinero.cero()
            return TotalesFactura(cero, cero, 0.0, cero, 0.0, cero, cero, 0.0, 0)
        subtotal = Dinero.cero()
        descuento = Dinero.cero()
        base = Dinero.cero()
        impuesto = Dinero.cero()
        costo = Dinero.cero()
        unidades = 0.0
        for linea in lineas:
            linea.validar()
            subtotal = subtotal + linea.subtotal_bruto
            descuento = descuento + linea.valor_descuento
            base = base + linea.base_gravable
            impuesto = impuesto + linea.valor_impuesto
            costo = costo + linea.costo_total
            unidades += linea.cantidad
        descuento_global = base.porcentaje(descuento_global_porcentaje)
        if not descuento_global.es_cero() and not base.es_cero():
            proporcion = 1 - (descuento_global.valor / base.valor)
            impuesto = Dinero.desde(impuesto.valor * proporcion)
        total = base - descuento_global + impuesto
        return TotalesFactura(
            subtotal=subtotal,
            descuento=descuento + descuento_global,
            descuento_porcentaje=descuento_global_porcentaje,
            impuesto=impuesto,
            impuesto_tarifa=lineas[0].impuesto_tarifa,
            total=total,
            costo=costo,
            unidades=unidades,
            cantidad_lineas=len(lineas))


@dataclass
class DatosCliente:
    """Datos del cliente que se imprimen en la factura."""

    nombre: str
    identificacion: str = ""
    telefono: str = ""
    direccion: str = ""
    correo: str = ""
    cliente_id: Optional[int] = None

    def validar(self) -> None:
        if not self.nombre or not self.nombre.strip():
            raise ErrorValidacion("Debe indicar el cliente de la factura.")


@dataclass
class Factura:
    """Factura de venta con su detalle y totales."""

    numero: str
    cliente: DatosCliente
    lineas: list = field(default_factory=list)
    fecha: Optional[datetime] = None
    forma_pago: str = "Efectivo"
    estado: str = "Pagada"
    observaciones: str = ""
    usuario: str = ""
    anulada: bool = False
    descuento_global: float = 0.0
    id: Optional[int] = None

    @property
    def totales(self) -> TotalesFactura:
        return CalculadoraFactura.totalizar(self.lineas, self.descuento_global)

    def validar(self) -> None:
        if not self.lineas:
            raise ErrorValidacion("La factura no tiene productos.")
        if not self.numero or not self.numero.strip():
            raise ErrorValidacion("La factura debe tener un numero.")
        self.cliente.validar()
        if self.forma_pago not in FORMAS_PAGO:
            raise ErrorValidacion("Forma de pago no valida: " + str(self.forma_pago) + ".")
        for linea in self.lineas:
            linea.validar()

    def verificar_existencias(self, productos: dict) -> None:
        """Comprueba TODO el detalle antes de guardar nada."""
        for linea in self.lineas:
            producto = productos.get(linea.producto_id)
            if producto is None:
                raise ErrorValidacion("El producto '" + linea.descripcion
                                      + "' ya no existe en el catalogo.")
            producto.exigir_existencias(linea.cantidad)

    def esta_anulada(self) -> bool:
        return self.anulada

    def exigir_no_anulada(self) -> None:
        if self.anulada:
            raise ErrorEstadoInvalido("La factura " + str(self.numero)
                                      + " esta anulada y no admite cambios.")
