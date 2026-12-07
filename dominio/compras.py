# -*- coding: utf-8 -*-
"""Entidades de compras a proveedores."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorValidacion

ESTADOS_COMPRA = ("Recibida", "Pendiente", "Anulada")


@dataclass
class LineaCompra:
    """Producto recibido de un proveedor."""

    producto_id: int
    codigo_barras: str
    descripcion: str
    cantidad: float
    costo_unitario: Dinero
    actualizar_costo: bool = True

    @property
    def total(self) -> Dinero:
        return self.costo_unitario * self.cantidad

    def validar(self) -> None:
        if self.cantidad <= 0:
            raise ErrorValidacion("La cantidad recibida de '" + self.descripcion
                                  + "' debe ser mayor que cero.")
        if self.costo_unitario.es_negativo():
            raise ErrorValidacion("El costo de '" + self.descripcion
                                  + "' no puede ser negativo.")


@dataclass
class Compra:
    """Compra registrada a un proveedor."""

    numero: str
    proveedor_id: Optional[int]
    proveedor_nombre: str
    lineas: list = field(default_factory=list)
    factura_proveedor: str = ""
    fecha: Optional[datetime] = None
    forma_pago: str = "Efectivo"
    estado: str = "Recibida"
    observaciones: str = ""
    usuario: str = ""
    id: Optional[int] = None

    @property
    def subtotal(self) -> Dinero:
        total = Dinero.cero()
        for linea in self.lineas:
            total = total + linea.total
        return total

    def validar(self) -> None:
        if not self.lineas:
            raise ErrorValidacion("La compra no tiene productos.")
        if not self.proveedor_nombre:
            raise ErrorValidacion("Debe indicar el proveedor de la compra.")
        if self.estado not in ESTADOS_COMPRA:
            raise ErrorValidacion("Estado de compra no valido: " + str(self.estado) + ".")
        for linea in self.lineas:
            linea.validar()
