# -*- coding: utf-8 -*-
"""
Perfiles de usuario y los modulos a los que da acceso cada uno.

Vive en el dominio porque es una regla del negocio: quien puede hacer que.
"""
from __future__ import annotations

from enum import Enum


class Perfil(str, Enum):
    """Perfiles de acceso del sistema."""

    ADMINISTRADOR = "administrador"
    VENDEDOR = "vendedor"
    ALMACENISTA = "almacenista"


ETIQUETA_PERFIL = {
    Perfil.ADMINISTRADOR: "Administrador",
    Perfil.VENDEDOR: "Vendedor",
    Perfil.ALMACENISTA: "Almacenista",
}


class Modulo(str, Enum):
    """Modulos de la aplicacion."""

    TABLERO = "panel"
    FACTURACION = "facturacion"
    ENTRADA = "entrada"
    INVENTARIO = "inventario"
    FACTURAS = "facturas"
    COMPRAS = "compras"
    CLIENTES = "clientes"
    PROVEEDORES = "proveedores"
    REPORTES = "reportes"
    USUARIOS = "usuarios"
    HISTORIAL = "historial"
    RESPALDO = "respaldo"
    CONFIGURACION = "configuracion"


MODULOS_POR_PERFIL = {
    Perfil.ADMINISTRADOR: tuple(Modulo),
    Perfil.VENDEDOR: (Modulo.TABLERO, Modulo.FACTURACION, Modulo.INVENTARIO,
                      Modulo.FACTURAS, Modulo.CLIENTES, Modulo.REPORTES),
    Perfil.ALMACENISTA: (Modulo.TABLERO, Modulo.ENTRADA, Modulo.INVENTARIO,
                         Modulo.COMPRAS, Modulo.PROVEEDORES, Modulo.REPORTES,
                         Modulo.HISTORIAL),
}


class PermisosDePerfil:
    """Devuelve los modulos permitidos para un perfil."""

    @staticmethod
    def para(perfil: Perfil) -> tuple:
        return MODULOS_POR_PERFIL.get(perfil, (Modulo.TABLERO,))

    @staticmethod
    def puede(perfil: Perfil, modulo: Modulo) -> bool:
        return modulo in PermisosDePerfil.para(perfil)
