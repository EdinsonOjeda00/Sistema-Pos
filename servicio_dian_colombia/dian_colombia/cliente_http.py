"""Cliente HTTP ligero (SDK) para consumir el servicio DIAN Colombia.

Permite integrar cualquier sistema comercial (POS, ERP, ecommerce) sin
acoplar dependencias tributarias internas.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urlencode

from dian_colombia.errores import ErrorDian


class ClienteHttpDian:
    """Cliente REST JSON de biblioteca estandar para ServidorApiDian.

    Attributes:
        url_base: URL raiz del servicio HTTP DIAN.
        api_key: Token enviado en la cabecera ``X-API-Key``.
        timeout: Tiempo maximo de espera por peticion en segundos.
    """

    def __init__(
        self,
        url_base: str = "http://127.0.0.1:8787",
        api_key: str = "",
        timeout: int = 30,
    ) -> None:
        """Inicializa el cliente REST DIAN.

        Args:
            url_base: Direccion base del servidor HTTP DIAN.
            api_key: Token de autenticacion API Key opcional.
            timeout: Tiempo maximo de espera en segundos.
        """
        self.url_base = url_base.rstrip("/")
        self.api_key = (api_key or "").strip()
        self.timeout = timeout

    def health(self) -> dict[str, Any]:
        """Consulta el estado operativo del servicio DIAN.

        Returns:
            Respuesta JSON del endpoint ``/api/v1/dian/health``.
        """
        return self._llamar("GET", "/api/v1/dian/health")

    def catalogos(self) -> dict[str, Any]:
        """Obtiene los catalogos tributarios oficiales DIAN.

        Returns:
            Respuesta JSON con todos los catalogos vigentes.
        """
        return self._llamar("GET", "/api/v1/dian/catalogos")

    def obtener_configuracion(self) -> dict[str, Any]:
        """Consulta la configuracion no sensible del emisor.

        Returns:
            Respuesta JSON con la configuracion activa.
        """
        return self._llamar("GET", "/api/v1/dian/configuracion")

    def actualizar_configuracion(self, cambios: Mapping[str, Any]) -> dict[str, Any]:
        """Actualiza parametros no sensibles del emisor en el servicio.

        Args:
            cambios: Diccionario con campos a actualizar.

        Returns:
            Configuracion actualizada retornada por la API.
        """
        return self._llamar("PUT", "/api/v1/dian/configuracion", cambios)

    def calcular_dv(self, nit: str, dv: str = "") -> dict[str, Any]:
        """Calcula y opcionalmente valida el digito de verificacion de un NIT.

        Args:
            nit: Numero de identificacion tributaria.
            dv: Digito de verificacion opcional para validar.

        Returns:
            Resultado del calculo y validacion del DV.
        """
        cuerpo: dict[str, Any] = {"nit": nit}
        if dv:
            cuerpo["dv"] = dv
        return self._llamar("POST", "/api/v1/dian/utilidades/dv", cuerpo)

    def prevalidar(self, operacion: Mapping[str, Any]) -> dict[str, Any]:
        """Prevalida una operacion comercial segun Anexo Tecnico 1.9.

        Args:
            operacion: Datos comerciales de la factura o documento equivalente.

        Returns:
            Resultado con bandera ``valido``, errores y advertencias.
        """
        return self._llamar("POST", "/api/v1/dian/prevalidar", operacion)

    def generar_xml(self, operacion: Mapping[str, Any]) -> dict[str, Any]:
        """Solicita la generacion de XML UBL 2.1, CUFE/CUDE y QR.

        Args:
            operacion: Payload comercial de la operacion.

        Returns:
            Resultado con metadatos y XML UBL 2.1 generado.
        """
        return self._llamar("POST", "/api/v1/dian/documentos/xml", operacion)

    def verificar_xml(self, xml_o_ruta: str) -> dict[str, Any]:
        """Analiza un XML oficial DIAN por contenido directo o ruta local.

        Args:
            xml_o_ruta: Contenido XML o ruta al archivo en el servidor.

        Returns:
            Metadatos analizados del XML oficial.
        """
        clave = "xml" if "<" in xml_o_ruta else "ruta_xml"
        return self._llamar("POST", "/api/v1/dian/documentos/verificar-xml", {clave: xml_o_ruta})

    def registrar_asistido(self, datos: Mapping[str, Any]) -> dict[str, Any]:
        """Registra un documento emitido mediante Servicio Gratuito DIAN.

        Args:
            datos: Datos de emision y evidencia oficial del documento.

        Returns:
            Documento almacenado con sus eventos.
        """
        return self._llamar("POST", "/api/v1/dian/documentos/asistido", datos)

    def transmitir(self, operacion: Mapping[str, Any]) -> dict[str, Any]:
        """Transmite un documento mediante software propio o proveedor tecnologico.

        Args:
            operacion: Payload comercial completo del documento.

        Returns:
            Documento persistido y respuesta oficial de DIAN.
        """
        return self._llamar("POST", "/api/v1/dian/documentos/transmitir", operacion)

    def consultar_estado(
        self,
        referencia_externa: str,
        es_zip: bool = False,
        usuario: str = "pos",
    ) -> dict[str, Any]:
        """Consulta el estado oficial de un documento previamente transmitido.

        Args:
            referencia_externa: Referencia externa del documento.
            es_zip: Indica si se consulta por ZipKey.
            usuario: Usuario que realiza la consulta.

        Returns:
            Documento actualizado y respuesta DIAN.
        """
        return self._llamar(
            "POST",
            "/api/v1/dian/documentos/consultar-estado",
            {
                "referencia_externa": referencia_externa,
                "es_zip": es_zip,
                "usuario": usuario,
            },
        )

    def obtener_documento(self, referencia_externa: str) -> dict[str, Any]:
        """Obtiene el detalle de un documento por su referencia externa.

        Args:
            referencia_externa: Identificador comercial del documento.

        Returns:
            Detalle completo del documento, eventos y notas.
        """
        referencia_url = quote(referencia_externa, safe="")
        return self._llamar("GET", f"/api/v1/dian/documentos/{referencia_url}")

    def listar_documentos(self, filtro: str = "", estado: str = "Todos") -> dict[str, Any]:
        """Lista documentos registrados filtrados por texto y estado.

        Args:
            filtro: Texto libre de busqueda.
            estado: Estado de validacion o ``"Todos"``.

        Returns:
            Listado y conteo total de documentos.
        """
        consulta = urlencode({"filtro": filtro, "estado": estado})
        return self._llamar("GET", f"/api/v1/dian/documentos?{consulta}")

    def emitir_nota(self, datos_nota: Mapping[str, Any]) -> dict[str, Any]:
        """Emite una Nota Credito, Debito o Ajuste POS sobre un documento validado.

        Args:
            datos_nota: Datos de referencia, concepto, motivo y numeracion.

        Returns:
            Nota creada con su XML UBL 2.1.
        """
        return self._llamar("POST", "/api/v1/dian/notas", datos_nota)

    def listar_notas(self, referencia_externa: str = "") -> dict[str, Any]:
        """Lista notas electronicas opcionalmente filtradas por referencia.

        Args:
            referencia_externa: Referencia externa del documento padre.

        Returns:
            Listado y conteo total de notas.
        """
        parametros = urlencode({"referencia_externa": referencia_externa})
        sufijo = f"?{parametros}" if referencia_externa else ""
        return self._llamar("GET", f"/api/v1/dian/notas{sufijo}")

    def _llamar(
        self,
        metodo: str,
        ruta: str,
        cuerpo: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.url_base}{ruta}"
        cabeceras = {"Accept": "application/json"}
        if self.api_key:
            cabeceras["X-API-Key"] = self.api_key
        datos = None
        if cuerpo is not None:
            datos = json.dumps(dict(cuerpo), ensure_ascii=False).encode("utf-8")
            cabeceras["Content-Type"] = "application/json"
        solicitud = urllib.request.Request(url, data=datos, headers=cabeceras, method=metodo)
        try:
            with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                cargado = json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            with exc:
                detalle = exc.read().decode("utf-8", errors="replace")
            raise ErrorDian(f"Error HTTP {exc.code} del servicio DIAN", detalle) from exc
        except urllib.error.URLError as exc:
            raise ErrorDian(
                "No fue posible conectar con el servicio DIAN",
                str(exc.reason),
            ) from exc
        if not isinstance(cargado, dict):
            raise ErrorDian("Respuesta invalida del servicio DIAN", "Se esperaba objeto JSON.")
        return cargado
