"""Controlador HTTP JSON stateless del servicio independiente DIAN Colombia.

Despacha rutas REST v1, valida X-API-Key/Bearer en tiempo constante y mapea
excepciones de dominio a codigos HTTP estandar (200/201/400/401/404/409/422).
"""

from __future__ import annotations

import hmac
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

from dian_colombia.dominio import (
    DatosCalculoCufe,
    calcular_cude,
    calcular_cufe,
    calcular_dv_nit,
    catalogos_dian_como_dict,
    construir_url_qr,
    es_nit_dv_valido,
    limpiar_nit,
    monto_dian,
)
from dian_colombia.errores import (
    ErrorDian,
    ErrorDuplicadoDian,
    ErrorEstadoDian,
    ErrorNoEncontradoDian,
    ErrorValidacionDian,
)
from dian_colombia.openapi import construir_openapi
from dian_colombia.servicio import ServicioFacturacionDian
from dian_colombia.telemetria import ContextoTraza, obtener_logger

LOG = obtener_logger(__name__)

RUTAS_PUBLICAS = ("/api/v1/dian/health", "/openapi.json")
PREFIJO_DOC = "/api/v1/dian/documentos/"


@dataclass(frozen=True)
class PeticionHttpDian:
    """Representa una solicitud HTTP entrante normalizada para el controlador.

    Attributes:
        metodo: Verbo HTTP en mayusculas (GET, POST, PUT).
        ruta: Ruta URL sin cadena de consulta.
        consulta: Parametros de query string parseados.
        cuerpo: Objeto JSON deserializado del cuerpo de la solicitud.
        cabeceras: Cabeceras HTTP de la solicitud.
        contexto: Contexto de traza propagado para observabilidad.
    """

    metodo: str
    ruta: str
    consulta: Mapping[str, list[str]] = field(default_factory=dict)
    cuerpo: Mapping[str, Any] = field(default_factory=dict)
    cabeceras: Mapping[str, str] = field(default_factory=dict)
    contexto: ContextoTraza = field(default_factory=ContextoTraza.nuevo)


class ControladorApiDian:
    """Enrutador HTTP JSON sobre ServicioFacturacionDian."""

    def __init__(
        self,
        proveedor_servicio: Callable[[], ServicioFacturacionDian],
        api_key: str = "",
    ) -> None:
        """Inicializa el controlador REST con proveedor de servicio y API Key.

        Args:
            proveedor_servicio: Fabrica sin argumentos que retorna el servicio activo.
            api_key: Token requerido para endpoints protegidos.
        """
        self._proveedor = proveedor_servicio
        self._api_key = (api_key or "").strip()

    @property
    def api_key(self) -> str:
        """Token API Key configurado para el controlador."""
        return self._api_key

    def manejar(self, peticion: PeticionHttpDian) -> tuple[int, dict[str, Any]]:
        """Autentica, enruta y traduce excepciones de dominio a respuestas HTTP JSON.

        Args:
            peticion: Solicitud HTTP normalizada con contexto de traza.

        Returns:
            Tupla ``(codigo_http, cuerpo_respuesta_json)``.
        """
        if not self._esta_autorizado(peticion.ruta, peticion.cabeceras):
            LOG.warning(
                "dian_api_no_autorizado",
                ruta=peticion.ruta,
                trace_id=peticion.contexto.trace_id,
            )
            return 401, {"ok": False, "error": "API Key invalida o ausente."}
        try:
            return self._enrutar(peticion)
        except ErrorNoEncontradoDian as exc:
            return 404, {"ok": False, "error": exc.texto()}
        except (ErrorEstadoDian, ErrorDuplicadoDian) as exc:
            return 409, {"ok": False, "error": exc.texto()}
        except (ErrorDian, ValueError) as exc:
            mensaje = exc.texto() if isinstance(exc, ErrorDian) else str(exc)
            LOG.warning(
                "dian_api_error_validacion",
                ruta=peticion.ruta,
                error=mensaje,
                trace_id=peticion.contexto.trace_id,
            )
            return 422, {"ok": False, "error": mensaje}

    def _enrutar(self, peticion: PeticionHttpDian) -> tuple[int, dict[str, Any]]:
        if peticion.metodo == "GET":
            return self._despachar_get(peticion.ruta, peticion.consulta)
        if peticion.metodo == "POST":
            return self._despachar_post(peticion)
        if peticion.metodo == "PUT":
            return self._despachar_put(peticion.ruta, peticion.cuerpo)
        return 405, {"ok": False, "error": f"Metodo HTTP no permitido: {peticion.metodo}"}

    def _esta_autorizado(self, ruta: str, cabeceras: Mapping[str, str]) -> bool:
        if not self._api_key or ruta in RUTAS_PUBLICAS:
            return True
        cabeceras_min = {clave.lower(): valor for clave, valor in cabeceras.items()}
        clave = cabeceras_min.get("x-api-key", "").strip()
        if not clave:
            autorizacion = cabeceras_min.get("authorization", "")
            if autorizacion.lower().startswith("bearer "):
                clave = autorizacion[7:].strip()
        return bool(clave) and hmac.compare_digest(clave, self._api_key)

    def _despachar_get(
        self,
        ruta: str,
        consulta: Mapping[str, list[str]],
    ) -> tuple[int, dict[str, Any]]:
        if ruta == "/openapi.json":
            return 200, construir_openapi()
        servicio = self._proveedor()
        rutas_estaticas: dict[str, Callable[[], tuple[int, dict[str, Any]]]] = {
            "/api/v1/dian/health": lambda: (
                200,
                {"ok": True, "servicio": "dian-colombia", **servicio.estado_servicio()},
            ),
            "/api/v1/dian/catalogos": lambda: (
                200,
                {"ok": True, "catalogos": catalogos_dian_como_dict()},
            ),
            "/api/v1/dian/configuracion": lambda: (
                200,
                {"ok": True, "configuracion": servicio.obtener_configuracion()},
            ),
            "/api/v1/dian/resumen": lambda: (200, {"ok": True, "resumen": servicio.resumen()}),
            "/api/v1/dian/documentos": lambda: self._get_documentos(servicio, consulta),
            "/api/v1/dian/notas": lambda: self._get_notas(servicio, consulta),
        }
        manejador = rutas_estaticas.get(ruta)
        if manejador is not None:
            return manejador()
        if ruta.startswith(PREFIJO_DOC):
            referencia = unquote(ruta[len(PREFIJO_DOC) :]).strip()
            if referencia and "/" not in referencia:
                return 200, {"ok": True, "documento": servicio.obtener_documento(referencia)}
        return 404, {"ok": False, "error": f"Ruta no encontrada: {ruta}"}

    def _despachar_put(
        self,
        ruta: str,
        cuerpo: Mapping[str, Any],
    ) -> tuple[int, dict[str, Any]]:
        if ruta == "/api/v1/dian/configuracion":
            configuracion = self._proveedor().actualizar_configuracion(cuerpo)
            return 200, {"ok": True, "configuracion": configuracion}
        return 404, {"ok": False, "error": f"Ruta no encontrada: {ruta}"}

    def _despachar_post(self, peticion: PeticionHttpDian) -> tuple[int, dict[str, Any]]:
        cuerpo = peticion.cuerpo
        if peticion.ruta == "/api/v1/dian/utilidades/dv":
            return self._post_dv(cuerpo)
        if peticion.ruta == "/api/v1/dian/utilidades/cufe":
            return self._post_cufe(cuerpo)
        servicio = self._proveedor()
        rutas: dict[
            str,
            Callable[[ServicioFacturacionDian, PeticionHttpDian], tuple[int, dict[str, Any]]],
        ] = {
            "/api/v1/dian/prevalidar": self._post_prevalidar,
            "/api/v1/dian/documentos/xml": self._post_generar_xml,
            "/api/v1/dian/documentos/verificar-xml": self._post_verificar_xml,
            "/api/v1/dian/documentos/asistido": self._post_asistido,
            "/api/v1/dian/documentos/transmitir": self._post_transmitir,
            "/api/v1/dian/documentos/consultar-estado": self._post_consultar,
            "/api/v1/dian/notas": self._post_nota,
        }
        manejador = rutas.get(peticion.ruta)
        if not manejador:
            return 404, {"ok": False, "error": f"Ruta no encontrada: {peticion.ruta}"}
        return manejador(servicio, peticion)

    @staticmethod
    def _get_documentos(
        servicio: ServicioFacturacionDian,
        consulta: Mapping[str, list[str]],
    ) -> tuple[int, dict[str, Any]]:
        filas = servicio.listar_documentos(
            filtro=_param(consulta, "filtro", ""),
            estado=_param(consulta, "estado", "Todos"),
            limite=_entero(consulta, "limite", 400),
        )
        return 200, {"ok": True, "total": len(filas), "documentos": filas}

    @staticmethod
    def _get_notas(
        servicio: ServicioFacturacionDian,
        consulta: Mapping[str, list[str]],
    ) -> tuple[int, dict[str, Any]]:
        referencia = _param(consulta, "referencia_externa", "") or None
        notas = servicio.listar_notas(
            referencia_externa=referencia,
            limite=_entero(consulta, "limite", 200),
        )
        return 200, {"ok": True, "total": len(notas), "notas": notas}

    @staticmethod
    def _post_dv(cuerpo: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
        nit = str(cuerpo.get("nit") or "").strip()
        if not nit:
            raise ErrorValidacionDian("Debe enviar el campo 'nit'.")
        resultado: dict[str, Any] = {
            "ok": True,
            "nit": limpiar_nit(nit),
            "dv": calcular_dv_nit(nit),
        }
        dv_enviado = str(cuerpo.get("dv") or "").strip()
        if dv_enviado:
            resultado["valido"] = es_nit_dv_valido(nit, dv_enviado)
        return 200, resultado

    @staticmethod
    def _post_cufe(cuerpo: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
        requeridos = (
            "numero_documento",
            "fecha_emision",
            "hora_emision",
            "valor_bruto",
            "valor_total",
            "nit_emisor",
            "clave_control",
        )
        faltan = [campo for campo in requeridos if cuerpo.get(campo) in (None, "")]
        if faltan:
            raise ErrorValidacionDian("Faltan campos obligatorios: " + ", ".join(faltan))
        ambiente = str(cuerpo.get("tipo_ambiente") or "2")
        es_cude = bool(cuerpo.get("es_cude", False))
        datos = DatosCalculoCufe(
            numero_documento=str(cuerpo["numero_documento"]),
            fecha_emision=str(cuerpo["fecha_emision"]),
            hora_emision=str(cuerpo["hora_emision"]),
            valor_bruto=monto_dian(cuerpo["valor_bruto"]),
            valor_iva=monto_dian(cuerpo.get("valor_iva", 0)),
            valor_inc=monto_dian(cuerpo.get("valor_inc", 0)),
            valor_ica=monto_dian(cuerpo.get("valor_ica", 0)),
            valor_total=monto_dian(cuerpo["valor_total"]),
            nit_emisor=str(cuerpo["nit_emisor"]),
            identificacion_adquirente=str(cuerpo.get("identificacion_adquirente") or ""),
            clave_control=str(cuerpo["clave_control"]),
            tipo_ambiente=ambiente,
        )
        codigo = calcular_cude(datos) if es_cude else calcular_cufe(datos)
        return 200, {
            "ok": True,
            "algoritmo": "CUDE-SHA384" if es_cude else "CUFE-SHA384",
            "codigo": codigo,
            "longitud": len(codigo),
            "qr_url": construir_url_qr(codigo, ambiente),
        }

    @staticmethod
    def _post_prevalidar(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        return 200, {"ok": True, "prevalidacion": servicio.prevalidar(peticion.cuerpo)}

    @staticmethod
    def _post_generar_xml(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        return 201, {"ok": True, "resultado": servicio.generar_xml(peticion.cuerpo)}

    @staticmethod
    def _post_verificar_xml(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        origen = str(peticion.cuerpo.get("xml") or peticion.cuerpo.get("ruta_xml") or "")
        return 200, {"ok": True, "analisis": servicio.verificar_xml_oficial(origen)}

    @staticmethod
    def _post_asistido(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        usuario = str(peticion.cuerpo.get("usuario") or "api_dian").strip()
        documento = servicio.registrar_asistido(
            peticion.cuerpo,
            usuario=usuario,
            contexto=peticion.contexto,
        )
        return 201, {"ok": True, "documento": documento}

    @staticmethod
    def _post_transmitir(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        usuario = str(peticion.cuerpo.get("usuario") or "api_dian").strip()
        resultado = servicio.transmitir(
            peticion.cuerpo,
            usuario=usuario,
            contexto=peticion.contexto,
        )
        return 200, {"ok": True, **resultado}

    @staticmethod
    def _post_consultar(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        referencia = str(peticion.cuerpo.get("referencia_externa") or "").strip()
        if not referencia:
            raise ErrorValidacionDian("Debe indicar 'referencia_externa'.")
        usuario = str(peticion.cuerpo.get("usuario") or "api_dian").strip()
        es_zip = bool(peticion.cuerpo.get("es_zip", False))
        resultado = servicio.consultar_estado(
            referencia,
            usuario=usuario,
            es_zip=es_zip,
            contexto=peticion.contexto,
        )
        return 200, {"ok": True, **resultado}

    @staticmethod
    def _post_nota(
        servicio: ServicioFacturacionDian,
        peticion: PeticionHttpDian,
    ) -> tuple[int, dict[str, Any]]:
        referencia = str(peticion.cuerpo.get("referencia_externa") or "").strip()
        if not referencia:
            raise ErrorValidacionDian("Debe indicar 'referencia_externa'.")
        usuario = str(peticion.cuerpo.get("usuario") or "api_dian").strip()
        nota = servicio.emitir_nota(
            referencia,
            peticion.cuerpo,
            usuario=usuario,
            contexto=peticion.contexto,
        )
        return 201, {"ok": True, "nota": nota}


def _param(consulta: Mapping[str, list[str]], clave: str, defecto: str = "") -> str:
    valores = consulta.get(clave)
    return str(valores[0]).strip() if valores else defecto


def _entero(consulta: Mapping[str, list[str]], clave: str, defecto: int) -> int:
    texto = _param(consulta, clave, "")
    return int(texto) if texto.isdigit() else defecto
