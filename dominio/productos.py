# -*- coding: utf-8 -*-
"""
Entidad Producto y sus reglas.

Sabe si un producto es valido, cuanto vale y si hay existencias para vender.
No conoce SQLite ni la pantalla.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorStockInsuficiente, ErrorValidacion

LONGITUD_MINIMA_CODIGO = 4
UNIDADES_VALIDAS = ("Unidad", "Caja", "Metro", "Kilo", "Litro", "Par", "Rollo",
                    "Servicio")


@dataclass
class Producto:
    """Producto del catalogo con su costo, precio y existencias."""

    id: Optional[int]
    codigo_barras: str
    nombre: str
    descripcion: str = ""
    categoria: str = "General"
    marca: str = ""
    referencia: str = ""
    unidad: str = "Unidad"
    costo: Dinero = field(default_factory=Dinero.cero)
    precio_venta: Dinero = field(default_factory=Dinero.cero)
    impuesto_tarifa: float = 19.0
    stock: float = 0.0
    stock_minimo: float = 5.0
    ubicacion: str = ""
    proveedor_id: Optional[int] = None
    activo: bool = True

    @property
    def utilidad_unitaria(self) -> Dinero:
        return self.precio_venta - self.costo

    @property
    def margen_porcentaje(self) -> float:
        if self.precio_venta.es_cero():
            return 0.0
        return round(self.utilidad_unitaria.valor / self.precio_venta.valor * 100.0, 2)

    def tiene_existencias(self, cantidad: float = 1.0) -> bool:
        return self.stock >= cantidad

    def esta_agotado(self) -> bool:
        return self.stock <= 0

    def esta_bajo_minimo(self) -> bool:
        return 0 < self.stock <= self.stock_minimo

    def valor_en_inventario(self) -> Dinero:
        return self.costo * self.stock

    def validar(self) -> None:
        if not self.nombre or not self.nombre.strip():
            raise ErrorValidacion("El nombre del producto es obligatorio.")
        if not self.codigo_barras or len(self.codigo_barras.strip()) < LONGITUD_MINIMA_CODIGO:
            raise ErrorValidacion(
                "El codigo de barras es obligatorio y debe tener al menos "
                + str(LONGITUD_MINIMA_CODIGO) + " caracteres.")
        if self.costo.es_negativo() or self.precio_venta.es_negativo():
            raise ErrorValidacion("El costo y el precio no pueden ser negativos.")
        if self.impuesto_tarifa < 0 or self.impuesto_tarifa > 100:
            raise ErrorValidacion("La tarifa de impuesto debe estar entre 0 y 100.")
        if self.unidad not in UNIDADES_VALIDAS:
            raise ErrorValidacion("Unidad no valida: " + str(self.unidad) + ".")

    def exigir_existencias(self, cantidad: float) -> None:
        if self.activo and self.stock < cantidad:
            raise ErrorStockInsuficiente(
                self.nombre,
                f"{self.stock:.2f} {self.unidad}",
                f"{cantidad:.2f} {self.unidad}")
