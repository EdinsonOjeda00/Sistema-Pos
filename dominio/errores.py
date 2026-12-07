# -*- coding: utf-8 -*-
"""
Excepciones del dominio.

Toda regla de negocio que se incumple lanza una de estas. La interfaz las
captura y muestra `texto_para_usuario()`; nunca ve el error tecnico.
"""
from __future__ import annotations


class ErrorDominio(Exception):
    """Base de todos los errores de reglas de negocio."""

    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle

    def texto_para_usuario(self) -> str:
        if not self.detalle:
            return self.mensaje
        return self.mensaje + chr(10) + self.detalle


class ErrorValidacion(ErrorDominio):
    """Un dato obligatorio falta o tiene un formato invalido."""


class ErrorStockInsuficiente(ErrorDominio):
    """Se intenta sacar del inventario mas de lo disponible."""

    def __init__(self, producto: str, disponible, solicitado):
        super().__init__(
            "Existencias insuficientes de '" + str(producto) + "'.",
            "Disponible: " + str(disponible) + " - solicitado: " + str(solicitado) + ".")


class ErrorDuplicado(ErrorDominio):
    """Ya existe un registro con ese identificador unico."""


class ErrorEstadoInvalido(ErrorDominio):
    """La operacion no es valida para el estado actual del documento."""


class ErrorAcceso(ErrorDominio):
    """El usuario no tiene permisos para la operacion."""


class ErrorNoEncontrado(ErrorDominio):
    """El registro solicitado no existe."""
