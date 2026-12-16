"""Especificacion OpenAPI 3.0.3 del servicio autonomo DIAN Colombia."""

from __future__ import annotations

from typing import Any


def _paths_openapi() -> dict[str, Any]:
    return {
        "/api/v1/dian/health": {"get": {"summary": "Estado del servicio (sin secretos)"}},
        "/api/v1/dian/catalogos": {"get": {"summary": "Catalogos oficiales DIAN Colombia"}},
        "/api/v1/dian/configuracion": {
            "get": {"summary": "Consulta configuracion tributaria del emisor (sin secretos)"},
            "put": {"summary": "Actualiza configuracion tributaria del emisor (sin secretos)"},
        },
        "/api/v1/dian/resumen": {
            "get": {"summary": "Resumen de estados de documentos y notas"},
        },
        "/api/v1/dian/utilidades/dv": {
            "post": {"summary": "Calculo y validacion de DV NIT"},
        },
        "/api/v1/dian/utilidades/cufe": {
            "post": {"summary": "Calculo SHA-384 de CUFE/CUDE y QR"},
        },
        "/api/v1/dian/prevalidar": {
            "post": {"summary": "Prevalidacion Anexo Tecnico 1.9"},
        },
        "/api/v1/dian/documentos": {
            "get": {"summary": "Listado de documentos electronicos"},
        },
        "/api/v1/dian/documentos/{referencia}": {
            "get": {"summary": "Detalle de documento, eventos y notas por referencia externa"},
        },
        "/api/v1/dian/documentos/xml": {
            "post": {"summary": "Generacion de XML UBL 2.1 + CUFE/CUDE"},
        },
        "/api/v1/dian/documentos/verificar-xml": {
            "post": {"summary": "Analisis de XML oficial DIAN"},
        },
        "/api/v1/dian/documentos/asistido": {
            "post": {"summary": "Registro asistido (Servicio Gratuito)"},
        },
        "/api/v1/dian/documentos/transmitir": {
            "post": {"summary": "Transmision oficial SOAP/Proveedor"},
        },
        "/api/v1/dian/documentos/consultar-estado": {
            "post": {"summary": "Consulta GetStatus/GetStatusZip"},
        },
        "/api/v1/dian/notas": {
            "get": {"summary": "Listado de Notas Credito, Debito y Ajuste POS"},
            "post": {"summary": "Emision de Nota Credito (91), Debito (92) o Ajuste POS (95)"},
        },
    }


def construir_openapi() -> dict[str, Any]:
    """Retorna el contrato OpenAPI 3.0.3 de la API DIAN Colombia.

    Returns:
        Diccionario compatible con la especificacion OpenAPI 3.0.3.
    """
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Servicio Independiente de Facturacion Electronica DIAN Colombia",
            "version": "1.0.0",
            "description": (
                "Complemento / microservicio autonomo para Facturacion Electronica "
                "y Documento Equivalente POS en Colombia (Resolucion 000165/2023, "
                "Anexo Tecnico FE 1.9, Anexo POS 1.0 y Plan.MD MOD-011)."
            ),
        },
        "components": {
            "securitySchemes": {
                "ApiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
            },
        },
        "paths": _paths_openapi(),
    }
