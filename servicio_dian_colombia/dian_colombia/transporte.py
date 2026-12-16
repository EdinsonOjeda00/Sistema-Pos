"""Adaptadores de transmision DIAN Colombia.

Diferencia estrictamente las tres modalidades oficiales:
1. AdaptadorServicioGratuito: operacion asistida sin automatizacion del portal.
2. ClienteSoapDian: software propio habilitado sobre WcfDianCustomerServices.
3. ClienteProveedorTecnologico: integracion HTTP REST con Proveedor Tecnologico.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from dian_colombia.dominio import AMBIENTES_DIAN, RespuestaTransmisionDian
from dian_colombia.errores import ErrorEstadoDian, ErrorValidacionDian
from dian_colombia.telemetria import VALOR_REDACTADO, obtener_logger

LOG = obtener_logger(__name__)

NS_SOAP = "http://www.w3.org/2003/05/soap-envelope"
NS_WSA = "http://www.w3.org/2005/08/addressing"
NS_WCF = "http://wcf.dian.colombia"
NS_WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
NS_WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"

ACCIONES_SOAP_DIAN = {
    "SendBillSync": "http://wcf.dian.colombia/IWcfDianCustomerServices/SendBillSync",
    "SendBillAsync": "http://wcf.dian.colombia/IWcfDianCustomerServices/SendBillAsync",
    "SendTestSetAsync": "http://wcf.dian.colombia/IWcfDianCustomerServices/SendTestSetAsync",
    "GetStatus": "http://wcf.dian.colombia/IWcfDianCustomerServices/GetStatus",
    "GetStatusZip": "http://wcf.dian.colombia/IWcfDianCustomerServices/GetStatusZip",
    "GetNumberingRange": "http://wcf.dian.colombia/IWcfDianCustomerServices/GetNumberingRange",
}


class AdaptadorServicioGratuito:
    """Modalidad 1: Servicio Gratuito DIAN (flujo asistido sin transmision directa)."""

    def transmitir(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
        opciones: Mapping[str, Any],
    ) -> RespuestaTransmisionDian:
        """Bloquea el envio automatico cuando esta activo el Servicio Gratuito DIAN.

        Args:
            nombre_zip: Nombre del archivo ZIP generado.
            contenido_zip_b64: Contenido Base64 del paquete ZIP.
            opciones: Opciones de transmision.

        Raises:
            ErrorEstadoDian: Siempre, por tratarse de modalidad asistida.
        """
        _ = (nombre_zip, contenido_zip_b64, opciones)
        raise ErrorEstadoDian(
            "La modalidad activa es 'servicio_gratuito'. El Servicio Gratuito de la DIAN "
            "no expone API publica de transmision directa; emita en el portal oficial "
            "y registre el CUFE, PDF y XML mediante el flujo asistido.",
        )

    def consultar_estado(
        self,
        track_id: str,
        es_zip: bool = False,
    ) -> RespuestaTransmisionDian:
        """Bloquea consultas SOAP en modalidad de Servicio Gratuito.

        Args:
            track_id: Identificador de seguimiento.
            es_zip: Indica si corresponde a un ZipKey.

        Raises:
            ErrorEstadoDian: Siempre, por tratarse de modalidad asistida.
        """
        _ = (track_id, es_zip)
        raise ErrorEstadoDian(
            "La consulta SOAP automatica solo aplica a 'software_propio' o "
            "'proveedor_tecnologico'. En modo asistido verifique el estado en el portal DIAN.",
        )


class ClienteSoapDian:
    """Modalidad 2: Cliente SOAP 1.2 para WcfDianCustomerServices (DIAN Colombia).

    Attributes:
        ambiente: Codigo de ambiente DIAN ("1" produccion, "2" habilitacion).
        endpoint: URL del Web Service DIAN destino.
        timeout: Tiempo maximo de espera HTTP en segundos.
        certificado_b64: Certificado publico en Base64 para cabecera WS-Security.
    """

    def __init__(
        self,
        ambiente: str = "2",
        timeout: int = 30,
        certificado_b64: str = "",
    ) -> None:
        """Inicializa el cliente SOAP DIAN para el ambiente indicado.

        Args:
            ambiente: Codigo de ambiente ("1" produccion o "2" habilitacion).
            timeout: Tiempo maximo de espera de red en segundos.
            certificado_b64: Certificado X.509 codificado en Base64 opcional.
        """
        info = AMBIENTES_DIAN.get(str(ambiente), AMBIENTES_DIAN["2"])
        self.ambiente = str(ambiente)
        self.endpoint = info["endpoint"]
        self.timeout = timeout
        self.certificado_b64 = certificado_b64

    def transmitir(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
        opciones: Mapping[str, Any],
    ) -> RespuestaTransmisionDian:
        """Selecciona la operacion SOAP DIAN adecuada segun ambiente y opciones.

        Args:
            nombre_zip: Nombre oficial del archivo ZIP.
            contenido_zip_b64: Paquete ZIP codificado en Base64.
            opciones: Opciones como ``test_set_id`` y ``asincrono``.

        Returns:
            Respuesta estructurada de DIAN.
        """
        test_set_id = str(opciones.get("test_set_id") or "").strip()
        asincrono = bool(opciones.get("asincrono", False))
        if self.ambiente == "2" and test_set_id:
            return self.enviar_set_pruebas(nombre_zip, contenido_zip_b64, test_set_id)
        if asincrono:
            return self.enviar_asincrono(nombre_zip, contenido_zip_b64)
        return self.enviar_sincrono(nombre_zip, contenido_zip_b64)

    def enviar_sincrono(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
    ) -> RespuestaTransmisionDian:
        """Envia un documento mediante la operacion ``SendBillSync``.

        Args:
            nombre_zip: Nombre oficial del paquete ZIP.
            contenido_zip_b64: Contenido Base64 del paquete ZIP.

        Returns:
            Respuesta estructurada de validacion inmediata.
        """
        parametros = {"fileName": nombre_zip, "contentFile": contenido_zip_b64}
        return self._invocar("SendBillSync", parametros)

    def enviar_asincrono(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
    ) -> RespuestaTransmisionDian:
        """Envia un lote mediante la operacion ``SendBillAsync``.

        Args:
            nombre_zip: Nombre oficial del paquete ZIP.
            contenido_zip_b64: Contenido Base64 del paquete ZIP.

        Returns:
            Respuesta estructurada con ZipKey de rastreo.
        """
        parametros = {"fileName": nombre_zip, "contentFile": contenido_zip_b64}
        return self._invocar("SendBillAsync", parametros)

    def enviar_set_pruebas(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
        test_set_id: str,
    ) -> RespuestaTransmisionDian:
        """Envia documentos al set de pruebas de habilitacion (``SendTestSetAsync``).

        Args:
            nombre_zip: Nombre oficial del paquete ZIP.
            contenido_zip_b64: Contenido Base64 del paquete ZIP.
            test_set_id: Identificador del set de pruebas asignado por DIAN.

        Returns:
            Respuesta estructurada con identificador de seguimiento.

        Raises:
            ErrorValidacionDian: Si ``test_set_id`` esta vacio.
        """
        if not test_set_id:
            raise ErrorValidacionDian("Se requiere test_set_id para SendTestSetAsync.")
        parametros = {
            "fileName": nombre_zip,
            "contentFile": contenido_zip_b64,
            "testSetId": test_set_id,
        }
        return self._invocar("SendTestSetAsync", parametros)

    def consultar_estado(
        self,
        track_id: str,
        es_zip: bool = False,
    ) -> RespuestaTransmisionDian:
        """Consulta el estado oficial mediante ``GetStatus`` o ``GetStatusZip``.

        Args:
            track_id: CUFE/CUDE o ZipKey a consultar.
            es_zip: Indica si ``track_id`` corresponde a un paquete ZIP.

        Returns:
            Respuesta estructurada con el estado oficial.

        Raises:
            ErrorValidacionDian: Si ``track_id`` esta vacio.
        """
        if not track_id:
            raise ErrorValidacionDian("Se requiere CUFE/CUDE o ZipKey para consultar estado.")
        operacion = "GetStatusZip" if es_zip else "GetStatus"
        return self._invocar(operacion, {"trackId": track_id})

    def construir_sobre_soap(self, operacion: str, parametros: Mapping[str, Any]) -> bytes:
        """Construye el sobre SOAP 1.2 con cabeceras WS-Addressing y WS-Security.

        Args:
            operacion: Nombre de la operacion WCF DIAN.
            parametros: Argumentos XML del cuerpo de la operacion.

        Returns:
            Sobre SOAP serializado en UTF-8.

        Raises:
            ErrorValidacionDian: Si la operacion SOAP no esta soportada.
        """
        accion = ACCIONES_SOAP_DIAN.get(operacion)
        if not accion:
            raise ErrorValidacionDian(f"Operacion SOAP DIAN no soportada: {operacion}")
        sobre = ET.Element(f"{{{NS_SOAP}}}Envelope")
        self._agregar_header_soap(sobre, accion)
        cuerpo = ET.SubElement(sobre, f"{{{NS_SOAP}}}Body")
        op_elem = ET.SubElement(cuerpo, f"{{{NS_WCF}}}{operacion}")
        for clave, valor in parametros.items():
            ET.SubElement(op_elem, f"{{{NS_WCF}}}{clave}").text = str(valor)
        return bytes(ET.tostring(sobre, encoding="utf-8", xml_declaration=True))

    def _agregar_header_soap(self, sobre: ET.Element, accion: str) -> None:
        header = ET.SubElement(sobre, f"{{{NS_SOAP}}}Header")
        ET.SubElement(header, f"{{{NS_WSA}}}Action").text = accion
        ET.SubElement(header, f"{{{NS_WSA}}}To").text = self.endpoint

        instante = datetime.now(UTC)
        expira = instante + timedelta(minutes=5)
        seguridad = ET.SubElement(header, f"{{{NS_WSSE}}}Security")
        marca_tiempo = ET.SubElement(
            seguridad,
            f"{{{NS_WSU}}}Timestamp",
            {"Id": f"TS-{uuid.uuid4()}"},
        )
        ET.SubElement(
            marca_tiempo,
            f"{{{NS_WSU}}}Created",
        ).text = instante.strftime("%Y-%m-%dT%H:%M:%SZ")
        ET.SubElement(
            marca_tiempo,
            f"{{{NS_WSU}}}Expires",
        ).text = expira.strftime("%Y-%m-%dT%H:%M:%SZ")
        if self.certificado_b64:
            token_binario = ET.SubElement(
                seguridad,
                f"{{{NS_WSSE}}}BinarySecurityToken",
                {
                    "EncodingType": (
                        "http://docs.oasis-open.org/wss/2004/01/"
                        "oasis-200401-wss-soap-message-security-1.0#Base64Binary"
                    ),
                    "ValueType": (
                        "http://docs.oasis-open.org/wss/2004/01/"
                        "oasis-200401-wss-x509-token-profile-1.0#X509v3"
                    ),
                },
            )
            token_binario.text = self.certificado_b64

    def _invocar(
        self,
        operacion: str,
        parametros: Mapping[str, Any],
    ) -> RespuestaTransmisionDian:
        xml_envio = self.construir_sobre_soap(operacion, parametros)
        accion = ACCIONES_SOAP_DIAN[operacion]
        solicitud = urllib.request.Request(
            self.endpoint,
            data=xml_envio,
            headers={
                "Content-Type": f'application/soap+xml; charset=utf-8; action="{accion}"',
                "Accept": "application/soap+xml, text/xml",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                crudo = respuesta.read()
        except urllib.error.HTTPError as exc:
            with exc:
                cuerpo_err = exc.read()
            LOG.warning("soap_dian_http_error", operacion=operacion, codigo=exc.code)
            return self.parsear_respuesta_soap(cuerpo_err, f"HTTP {exc.code}")
        except urllib.error.URLError as exc:
            LOG.error("soap_dian_red_error", operacion=operacion, razon=str(exc.reason))
            return RespuestaTransmisionDian(
                exitoso=False,
                es_valido=False,
                codigo_estado="NET_ERR",
                descripcion_estado="Error de conexion con Web Service DIAN",
                mensaje_estado=str(exc.reason),
            )
        LOG.info("soap_dian_invocado", operacion=operacion, ambiente=self.ambiente)
        return self.parsear_respuesta_soap(crudo)

    @staticmethod
    def parsear_respuesta_soap(
        xml_respuesta: bytes,
        respaldo_error: str = "",
    ) -> RespuestaTransmisionDian:
        """Interpreta la respuesta XML SOAP de DIAN en RespuestaTransmisionDian.

        Args:
            xml_respuesta: Bytes XML retornados por el endpoint SOAP DIAN.
            respaldo_error: Texto de respaldo cuando la respuesta no trae detalle.

        Returns:
            Instancia de RespuestaTransmisionDian con estado, errores y track_id.
        """
        texto_raw = xml_respuesta.decode("utf-8", errors="replace")
        try:
            raiz = ET.fromstring(xml_respuesta)
        except ET.ParseError:
            return RespuestaTransmisionDian(
                exitoso=False,
                es_valido=False,
                codigo_estado="PARSE_ERR",
                descripcion_estado=respaldo_error or "Respuesta SOAP no interpretable",
                mensaje_estado=texto_raw[:300],
                xml_respuesta=texto_raw,
            )

        es_valido = _texto_local(raiz, "IsValid").lower() == "true"
        codigo = _texto_local(raiz, "StatusCode") or ("00" if es_valido else "99")
        descripcion = _texto_local(raiz, "StatusDescription") or respaldo_error
        mensaje = _texto_local(raiz, "StatusMessage")
        track_id = _texto_local(raiz, "ZipKey") or _texto_local(raiz, "XmlDocumentKey")
        errores = tuple(_todos_local(raiz, "string"))
        aprobado = es_valido and codigo == "00"
        return RespuestaTransmisionDian(
            exitoso=bool(es_valido or track_id),
            es_valido=aprobado,
            codigo_estado=codigo,
            descripcion_estado=descripcion,
            mensaje_estado=mensaje,
            track_id=track_id,
            errores=errores,
            xml_respuesta=texto_raw,
            fecha_validacion=(datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S") if aprobado else ""),
        )


class ClienteProveedorTecnologico:
    """Modalidad 3: Adaptador HTTP REST para Proveedor Tecnologico autorizado.

    Attributes:
        url_base: URL base del servicio REST del Proveedor Tecnologico.
        token: Token Bearer leido desde variable de entorno.
        timeout: Tiempo maximo de espera HTTP en segundos.
    """

    def __init__(self, url_base: str, token: str, timeout: int = 30) -> None:
        """Inicializa el cliente REST del Proveedor Tecnologico.

        Args:
            url_base: URL base del API del proveedor.
            token: Token Bearer de autenticacion.
            timeout: Tiempo maximo de espera por peticion en segundos.
        """
        self.url_base = (url_base or "").rstrip("/")
        self.token = token or ""
        self.timeout = timeout

    def transmitir(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
        opciones: Mapping[str, Any],
    ) -> RespuestaTransmisionDian:
        """Envia un documento empaquetado al Proveedor Tecnologico.

        Args:
            nombre_zip: Nombre oficial del archivo ZIP.
            contenido_zip_b64: Contenido ZIP en Base64.
            opciones: Opciones adicionales de envio.

        Returns:
            Respuesta normalizada del proveedor.
        """
        self._verificar_config()
        payload = {
            "file_name": nombre_zip,
            "content_base64": contenido_zip_b64,
            "options": dict(opciones),
        }
        return self._post_json(f"{self.url_base}/documents", payload)

    def consultar_estado(
        self,
        track_id: str,
        es_zip: bool = False,
    ) -> RespuestaTransmisionDian:
        """Consulta el estado de un documento en el Proveedor Tecnologico.

        Args:
            track_id: Identificador de seguimiento del proveedor o DIAN.
            es_zip: Indica si consulta estado de lote ZIP.

        Returns:
            Respuesta normalizada con el estado actual.

        Raises:
            ErrorValidacionDian: Si ``track_id`` esta vacio.
        """
        self._verificar_config()
        if not track_id:
            raise ErrorValidacionDian("Se requiere track_id para consultar estado.")
        sufijo = "zip-status" if es_zip else "status"
        return self._get_json(f"{self.url_base}/documents/{track_id}/{sufijo}")

    def _verificar_config(self) -> None:
        if not self.url_base:
            raise ErrorValidacionDian("Configure la URL del Proveedor Tecnologico (pt_url).")
        if not self.token:
            raise ErrorValidacionDian(
                "Falta el token del Proveedor Tecnologico en variable de entorno.",
            )

    def _post_json(self, url: str, payload: Mapping[str, Any]) -> RespuestaTransmisionDian:
        datos = json.dumps(dict(payload)).encode("utf-8")
        solicitud = urllib.request.Request(
            url,
            data=datos,
            headers=self._cabeceras(),
            method="POST",
        )
        return self._ejecutar_json(solicitud)

    def _get_json(self, url: str) -> RespuestaTransmisionDian:
        solicitud = urllib.request.Request(url, headers=self._cabeceras(), method="GET")
        return self._ejecutar_json(solicitud)

    def _cabeceras(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _ejecutar_json(self, solicitud: urllib.request.Request) -> RespuestaTransmisionDian:
        try:
            with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                cuerpo = json.loads(respuesta.read().decode("utf-8"))
        except (urllib.error.URLError, ValueError) as exc:
            LOG.warning(
                "proveedor_tecnologico_error",
                url=solicitud.full_url,
                token=VALOR_REDACTADO,
                error=str(exc),
            )
            return RespuestaTransmisionDian(
                exitoso=False,
                es_valido=False,
                codigo_estado="PT_ERR",
                descripcion_estado="Error comunicacion Proveedor Tecnologico",
                mensaje_estado=str(exc),
            )
        es_valido = bool(cuerpo.get("is_valid", False))
        return RespuestaTransmisionDian(
            exitoso=bool(cuerpo.get("success", es_valido)),
            es_valido=es_valido,
            codigo_estado=str(cuerpo.get("status_code", "")),
            descripcion_estado=str(cuerpo.get("status_description", "")),
            mensaje_estado=str(cuerpo.get("status_message", "")),
            track_id=str(cuerpo.get("track_id", "")),
            errores=tuple(cuerpo.get("errors", []) or []),
            fecha_validacion=str(cuerpo.get("validation_date", "")),
        )


def _texto_local(raiz: ET.Element, nombre: str) -> str:
    for elem in raiz.iter():
        if elem.tag.split("}", 1)[-1] == nombre and elem.text:
            return elem.text.strip()
    return ""


def _todos_local(raiz: ET.Element, nombre: str) -> list[str]:
    return [
        elem.text.strip()
        for elem in raiz.iter()
        if elem.tag.split("}", 1)[-1] == nombre and elem.text and elem.text.strip()
    ]
