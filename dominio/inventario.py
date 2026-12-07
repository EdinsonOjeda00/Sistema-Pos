# -*- coding: utf-8 -*-
"""
Entidades del inventario: el movimiento y sus tipos.

Un movimiento es un hecho inmutable. El stock de un producto es la suma de sus
movimientos, lo que permite auditar cualquier diferencia.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorValidacion


class TipoMovimiento:
    """Tipos de movimiento del inventario."""

    INICIAL = "INICIAL"
    ENTRADA = "ENTRADA"
    SALIDA = "SALIDA"
    AJUSTE = "AJUSTE"
    DEVOLUCION = "DEVOLUCION"

    TODOS = (INICIAL, ENTRADA, SALIDA, AJUSTE, DEVOLUCION)
    QUE_SUMAN = (INICIAL, ENTRADA, DEVOLUCION)
    QUE_RESTAN = (SALIDA,)


class OrigenMovimiento:
    """Modulos que pueden generar un movimiento."""

    INVENTARIO = "INVENTARIO"
    VENTA = "VENTA"
    COMPRA = "COMPRA"
    ANULACION = "ANULACION"


@dataclass
class Movimiento:
    """Entrada o salida de mercancia del inventario."""

    producto_id: int
    tipo: str
    cantidad: float
    costo_unitario: Dinero = field(default_factory=Dinero.cero)
    saldo_resultante: float = 0.0
    fecha: Optional[datetime] = None
    referencia: str = ""
    origen: str = ""
    origen_id: Optional[int] = None
    usuario: str = ""
    observacion: str = ""
    id: Optional[int] = None

    def validar(self) -> None:
        if self.tipo not in TipoMovimiento.TODOS:
            raise ErrorValidacion("Tipo de movimiento no valido: " + str(self.tipo) + ".")
        if self.cantidad == 0:
            raise ErrorValidacion("La cantidad del movimiento no puede ser cero.")
        if self.tipo in TipoMovimiento.QUE_RESTAN and self.cantidad > 0:
            raise ErrorValidacion(
                "Una salida de inventario debe registrarse con cantidad negativa.")

    @property
    def suma_existencias(self) -> bool:
        return self.tipo in TipoMovimiento.QUE_SUMAN

    @property
    def es_salida(self) -> bool:
        return self.tipo in TipoMovimiento.QUE_RESTAN or self.cantidad < 0


@dataclass
class AlertaInventario:
    """Producto que requiere atencion por sus existencias."""

    producto_id: int
    codigo_barras: str
    nombre: str
    stock: float
    stock_minimo: float

    @property
    def agotado(self) -> bool:
        return self.stock <= 0

    @property
    def cantidad_sugerida_pedir(self) -> float:
        return max(self.stock_minimo * 2 - self.stock, 0.0)
