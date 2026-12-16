"""Telemetria estructurada, contexto de traza y redaccion de secretos DIAN."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from typing import Any

import structlog

CLAVES_SENSIBLES = frozenset(
    {
        "clave_tecnica",
        "software_pin",
        "cert_password",
        "pt_token",
        "dian_password",
        "api_key",
        "authorization",
        "x-api-key",
        "clave_certificado",
        "password",
        "token",
    },
)

VALOR_REDACTADO = "<redacted>"


@dataclass(frozen=True)
class ContextoTraza:
    """Contexto inmutable de correlacion para operaciones y peticiones DIAN.

    Attributes:
        trace_id: Identificador unico de traza de la solicitud o flujo.
        parent_span_id: Identificador opcional del tramo padre.
        session_id: Identificador opcional de sesion o referencia externa.
        operacion: Nombre breve de la operacion ejecutada.
    """

    trace_id: str
    parent_span_id: str | None = None
    session_id: str | None = None
    operacion: str = "dian"

    @classmethod
    def nuevo(
        cls,
        operacion: str = "dian",
        trace_id: str | None = None,
        session_id: str | None = None,
    ) -> ContextoTraza:
        """Crea un contexto de traza nuevo o reutiliza uno existente.

        Args:
            operacion: Nombre de la operacion asociada a la traza.
            trace_id: Identificador externo a propagar si ya existe.
            session_id: Identificador de sesion o documento relacionado.

        Returns:
            Instancia inmutable de ContextoTraza.
        """
        identificador = (trace_id or "").strip() or uuid.uuid4().hex
        return cls(trace_id=identificador, session_id=session_id, operacion=operacion)


def _es_clave_sensible(clave: str) -> bool:
    texto = clave.strip().lower()
    return texto in CLAVES_SENSIBLES or any(
        marca in texto for marca in ("password", "secret", "clave_tecnica", "pin", "token")
    )


def _sanear_valor(valor: object) -> object:
    if isinstance(valor, Mapping):
        return redactar_estructura(valor)
    if isinstance(valor, list):
        return [_sanear_valor(elemento) for elemento in valor]
    return valor


def redactar_estructura(datos: Mapping[str, Any]) -> dict[str, Any]:
    """Genera una copia con secretos reemplazados por un marcador seguro.

    Args:
        datos: Diccionario o mapeo de entrada potencialmente con credenciales.

    Returns:
        Copia del diccionario con claves sensibles redactadas.
    """
    resultado: dict[str, Any] = {}
    for clave, valor in datos.items():
        clave_texto = str(clave)
        if _es_clave_sensible(clave_texto):
            resultado[clave_texto] = VALOR_REDACTADO if valor not in (None, "") else ""
        else:
            resultado[clave_texto] = _sanear_valor(valor)
    return resultado


def _procesador_redaccion(
    _logger: Any,
    _metodo: str,
    evento: MutableMapping[str, Any],
) -> Mapping[str, Any]:
    return redactar_estructura(evento)


def configurar_logging(nivel: str = "INFO", formato: str = "json") -> None:
    """Configura structlog para salidas estructuradas en JSON o consola.

    Args:
        nivel: Nivel minimo de registro (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        formato: Formato de salida ("json" o "console").
    """
    nivel_numerico = getattr(logging, nivel.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", level=nivel_numerico)
    renderizador: structlog.types.Processor = (
        structlog.processors.JSONRenderer()
        if formato.lower() == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.stdlib.add_log_level,
            _procesador_redaccion,
            renderizador,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(nivel_numerico),
        cache_logger_on_first_use=True,
    )


def obtener_logger(nombre: str) -> Any:
    """Retorna un logger estructurado de structlog para el modulo dado.

    Args:
        nombre: Nombre del modulo emisor del registro.

    Returns:
        Instancia de logger estructurado.
    """
    return structlog.get_logger(nombre)
