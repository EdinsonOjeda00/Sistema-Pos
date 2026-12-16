"""Complemento / Servicio Independiente de Facturacion Electronica DIAN Colombia.

Puede utilizarse directamente como libreria Python instalable o ejecutarse como
servicio HTTP REST independiente (``py -m dian_colombia``).
"""

from __future__ import annotations

from dian_colombia.cliente_http import ClienteHttpDian
from dian_colombia.configuracion import ConfiguracionServicioDian
from dian_colombia.dominio import (
    AMBIENTES_DIAN,
    ESTADOS_DIAN,
    MODALIDADES_DIAN,
    TIPOS_DOCUMENTO_DIAN,
    calcular_cude,
    calcular_cufe,
    calcular_dv_nit,
    catalogos_dian_como_dict,
    validar_nit_dv,
)
from dian_colombia.errores import (
    ErrorDian,
    ErrorDuplicadoDian,
    ErrorEstadoDian,
    ErrorNoEncontradoDian,
    ErrorValidacionDian,
)
from dian_colombia.servicio import ServicioFacturacionDian
from dian_colombia.servidor import ServidorApiDian, crear_servidor_dian

__all__ = [
    "AMBIENTES_DIAN",
    "ESTADOS_DIAN",
    "MODALIDADES_DIAN",
    "TIPOS_DOCUMENTO_DIAN",
    "ClienteHttpDian",
    "ConfiguracionServicioDian",
    "ErrorDian",
    "ErrorDuplicadoDian",
    "ErrorEstadoDian",
    "ErrorNoEncontradoDian",
    "ErrorValidacionDian",
    "ServicioFacturacionDian",
    "ServidorApiDian",
    "calcular_cude",
    "calcular_cufe",
    "calcular_dv_nit",
    "catalogos_dian_como_dict",
    "crear_servidor_dian",
    "validar_nit_dv",
]
