# -*- coding: utf-8 -*-
"""
Objeto de valor Dinero.

Encapsula el importe y su moneda y centraliza el redondeo, para que ningun
calculo arrastre errores de coma flotante. Es inmutable.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

DECIMALES = Decimal("0.01")


@dataclass(frozen=True)
class Dinero:
    """Importe monetario con su moneda. Inmutable."""

    importe: Decimal
    moneda: str = "COP"

    @classmethod
    def desde(cls, valor, moneda: str = "COP") -> "Dinero":
        if isinstance(valor, Dinero):
            return valor
        return cls(Decimal(str(valor or 0)).quantize(DECIMALES, ROUND_HALF_UP), moneda)

    @classmethod
    def cero(cls, moneda: str = "COP") -> "Dinero":
        return cls(Decimal("0.00"), moneda)

    def _misma_moneda(self, otro: "Dinero") -> None:
        if self.moneda != otro.moneda:
            raise ValueError("Monedas distintas: " + self.moneda + " y " + otro.moneda)

    def __add__(self, otro: "Dinero") -> "Dinero":
        self._misma_moneda(otro)
        return Dinero.desde(self.importe + otro.importe, self.moneda)

    def __sub__(self, otro: "Dinero") -> "Dinero":
        self._misma_moneda(otro)
        return Dinero.desde(self.importe - otro.importe, self.moneda)

    def __mul__(self, factor) -> "Dinero":
        return Dinero.desde(self.importe * Decimal(str(factor)), self.moneda)

    def __truediv__(self, divisor) -> "Dinero":
        return Dinero.desde(self.importe / Decimal(str(divisor)), self.moneda)

    def porcentaje(self, tanto_por_ciento) -> "Dinero":
        return Dinero.desde(self.importe * Decimal(str(tanto_por_ciento)) / Decimal(100),
                            self.moneda)

    def __eq__(self, otro) -> bool:
        if not isinstance(otro, Dinero):
            return NotImplemented
        return self.importe == otro.importe and self.moneda == otro.moneda

    def __lt__(self, otro: "Dinero") -> bool:
        return self.importe < otro.importe

    def __le__(self, otro: "Dinero") -> bool:
        return self.importe <= otro.importe

    def __gt__(self, otro: "Dinero") -> bool:
        return self.importe > otro.importe

    def __ge__(self, otro: "Dinero") -> bool:
        return self.importe >= otro.importe

    def __hash__(self) -> int:
        return hash((self.importe, self.moneda))

    @property
    def valor(self) -> float:
        return float(self.importe)

    def es_cero(self) -> bool:
        return self.importe == 0

    def es_negativo(self) -> bool:
        return self.importe < 0

    def __str__(self) -> str:
        return str(self.importe) + " " + self.moneda
