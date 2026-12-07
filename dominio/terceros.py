# -*- coding: utf-8 -*-
"""Entidades de clientes y proveedores."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorValidacion

TIPOS_CLIENTE = ("Cliente", "Empresa", "Credito", "Consumidor final")


@dataclass
class Cliente:
    """Cliente al que se le factura."""

    nombre: str
    identificacion: str = ""
    telefono: str = ""
    direccion: str = ""
    correo: str = ""
    ciudad: str = ""
    tipo: str = "Cliente"
    cupo_credito: Optional[Dinero] = None
    notas: str = ""
    id: Optional[int] = None

    def __post_init__(self):
        if self.cupo_credito is None:
            self.cupo_credito = Dinero.cero()

    def validar(self) -> None:
        if not self.nombre or not self.nombre.strip():
            raise ErrorValidacion("El nombre del cliente es obligatorio.")
        if self.tipo not in TIPOS_CLIENTE:
            raise ErrorValidacion("Tipo de cliente no valido: " + str(self.tipo) + ".")
        if self.correo and "@" not in self.correo:
            raise ErrorValidacion("El correo electronico no tiene un formato valido.")

    @property
    def es_consumidor_final(self) -> bool:
        return self.tipo == "Consumidor final"

    def puede_comprar_a_credito(self, monto: Dinero, saldo_actual: Dinero) -> bool:
        if self.cupo_credito.es_cero():
            return False
        return (saldo_actual + monto) <= self.cupo_credito


@dataclass
class Proveedor:
    """Proveedor del que se recibe mercancia."""

    nombre: str
    identificacion: str = ""
    contacto: str = ""
    telefono: str = ""
    direccion: str = ""
    correo: str = ""
    ciudad: str = ""
    notas: str = ""
    id: Optional[int] = None

    def validar(self) -> None:
        if not self.nombre or not self.nombre.strip():
            raise ErrorValidacion("El nombre del proveedor es obligatorio.")
