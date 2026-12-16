"""Servidor HTTP local del servicio independiente DIAN Colombia.

Usa ThreadingHTTPServer (stdlib Python), enlaza por defecto a loopback
(127.0.0.1:8787) y abre/cierra la conexion SQLite de forma segura por peticion.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from dian_colombia.configuracion import ConfiguracionServicioDian
from dian_colombia.controlador import ControladorApiDian, PeticionHttpDian
from dian_colombia.servicio import ServicioFacturacionDian
from dian_colombia.telemetria import ContextoTraza, obtener_logger

LOG = obtener_logger(__name__)
LIMITE_CUERPO_BYTES = 5 * 1024 * 1024


class _FabricaServicioPorPeticion:
    """Abre y cierra una instancia limpia de ServicioFacturacionDian por peticion."""

    def __init__(
        self,
        carpeta_datos: str,
        opciones: Mapping[str, Any] | None = None,
    ) -> None:
        self._carpeta = os.path.abspath(carpeta_datos)
        opc = opciones or {}
        self._firmador = opc.get("firmador")
        self._transmisor = opc.get("transmisor")
        with ServicioFacturacionDian(self._carpeta):
            pass

    @contextmanager
    def abrir(self) -> Iterator[ServicioFacturacionDian]:
        servicio = ServicioFacturacionDian(
            self._carpeta,
            firmador=self._firmador,
            transmisor=self._transmisor,
        )
        try:
            yield servicio
        finally:
            servicio.cerrar()


class ServidorApiDian(ThreadingHTTPServer):
    """Servidor HTTP multihilo para el servicio independiente DIAN.

    Attributes:
        api_key: Token de autenticacion para rutas protegidas.
        contexto_servicio: Gestor de contexto que entrega el servicio DIAN.
        bloqueo: Bloqueo opcional para pruebas con stubs en memoria.
    """

    allow_reuse_address = True

    def __init__(
        self,
        direccion: tuple[str, int],
        api_key: str,
        contexto_servicio: Callable[[], AbstractContextManager[ServicioFacturacionDian]],
        bloqueo: threading.Lock | None = None,
    ) -> None:
        """Inicializa el servidor HTTP DIAN.

        Args:
            direccion: Par ``(host, puerto)`` de escucha.
            api_key: Token de autenticacion requerido por el controlador.
            contexto_servicio: Context manager factory por solicitud HTTP.
            bloqueo: Lock opcional para serializar peticiones con stubs.
        """
        self.api_key = api_key
        self.contexto_servicio = contexto_servicio
        self.bloqueo = bloqueo
        super().__init__(direccion, _ManejadorHttpDian)


class _ManejadorHttpDian(BaseHTTPRequestHandler):
    """Manejador HTTP JSON para GET, POST y PUT."""

    server: ServidorApiDian

    def do_GET(self) -> None:
        """Procesa solicitudes HTTP GET."""
        self._procesar("GET")

    def do_POST(self) -> None:
        """Procesa solicitudes HTTP POST."""
        self._procesar("POST")

    def do_PUT(self) -> None:
        """Procesa solicitudes HTTP PUT."""
        self._procesar("PUT")

    def log_message(self, format: str, *args: object) -> None:
        """Redirige registros HTTP estandar hacia logging estructurado."""
        LOG.debug("http_servidor_evento", formato=format, argumentos=args)

    def _procesar(self, metodo: str) -> None:
        url = urlparse(self.path)
        consulta = parse_qs(url.query)
        cuerpo, error = self._leer_json() if metodo in ("POST", "PUT") else ({}, None)
        if error is not None:
            self._responder(error[0], error[1])
            return
        cabeceras = dict(self.headers.items())
        trace_id = cabeceras.get("X-Trace-Id") or cabeceras.get("x-trace-id")
        contexto = ContextoTraza.nuevo(operacion=f"{metodo} {url.path}", trace_id=trace_id)
        peticion = PeticionHttpDian(
            metodo=metodo,
            ruta=url.path,
            consulta=consulta,
            cuerpo=cuerpo,
            cabeceras=cabeceras,
            contexto=contexto,
        )
        codigo, datos = self._despachar(peticion)
        LOG.info(
            "http_peticion_completada",
            metodo=metodo,
            ruta=url.path,
            codigo=codigo,
            trace_id=contexto.trace_id,
        )
        self._responder(codigo, datos, contexto.trace_id)

    def _despachar(self, peticion: PeticionHttpDian) -> tuple[int, dict[str, Any]]:
        if self.server.bloqueo is not None:
            with self.server.bloqueo:
                return self._ejecutar_con_contexto(peticion)
        return self._ejecutar_con_contexto(peticion)

    def _ejecutar_con_contexto(self, peticion: PeticionHttpDian) -> tuple[int, dict[str, Any]]:
        with self.server.contexto_servicio() as servicio:
            controlador = ControladorApiDian(lambda: servicio, api_key=self.server.api_key)
            return controlador.manejar(peticion)

    def _leer_json(self) -> tuple[dict[str, Any], tuple[int, dict[str, Any]] | None]:
        largo = int(self.headers.get("Content-Length", "0") or 0)
        if largo > LIMITE_CUERPO_BYTES:
            return {}, (413, {"ok": False, "error": "Cuerpo de solicitud excede 5 MB."})
        if largo <= 0:
            return {}, None
        crudo = self.rfile.read(largo)
        try:
            datos = json.loads(crudo.decode("utf-8"))
        except UnicodeDecodeError, ValueError:
            return {}, (400, {"ok": False, "error": "Cuerpo JSON invalido."})
        if not isinstance(datos, dict):
            return {}, (400, {"ok": False, "error": "Se esperaba un objeto JSON."})
        return datos, None

    def _responder(
        self,
        codigo: int,
        payload: Mapping[str, Any],
        trace_id: str = "",
    ) -> None:
        crudo = json.dumps(dict(payload), ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(crudo)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if trace_id:
            self.send_header("X-Trace-Id", trace_id)
        self.end_headers()
        self.wfile.write(crudo)


def crear_servidor_dian(
    carpeta_datos: str = "./datos_dian",
    host: str = "127.0.0.1",
    puerto: int = 8787,
    opciones: Mapping[str, Any] | None = None,
) -> ServidorApiDian:
    """Instancia el servidor HTTP independiente del complemento DIAN.

    Args:
        carpeta_datos: Directorio autonomo para base SQLite y XMLs.
        host: Interfaz de red local donde escuchar.
        puerto: Puerto TCP de escucha (0 asigna uno efimero).
        opciones: Diccionario opcional con ``api_key``, ``firmador`` y ``transmisor``.

    Returns:
        ServidorApiDian listo para atender solicitudes.
    """
    opc = opciones or {}
    configuracion = ConfiguracionServicioDian(
        os.path.join(os.path.abspath(carpeta_datos), "dian_config.json"),
    )
    api_key_explicita = opc.get("api_key")
    api_key = (
        str(api_key_explicita).strip()
        if api_key_explicita is not None
        else configuracion.obtener_api_key()
    )
    fabrica = _FabricaServicioPorPeticion(carpeta_datos, opc)
    bloqueo = threading.Lock() if opc.get("transmisor") is not None else None
    return ServidorApiDian((host, int(puerto)), api_key, fabrica.abrir, bloqueo=bloqueo)
