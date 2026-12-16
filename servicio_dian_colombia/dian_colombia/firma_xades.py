"""Firma digital XAdES-EPES (Politica de Firma DIAN v2) y empaquetado ZIP oficial.

Regla de seguridad y cumplimiento:
- Nunca genera firmas falsas ni simula certificados digitales.
- Las contrasenas de certificados .p12/.pfx se reciben en memoria o desde
  variables de entorno, nunca se persisten en texto plano en SQLite ni logs.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import uuid
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Protocol

from dian_colombia.dominio import (
    POLITICA_FIRMA_DIAN_HASH_SHA256,
    POLITICA_FIRMA_DIAN_URL,
)
from dian_colombia.errores import ErrorValidacionDian
from dian_colombia.telemetria import VALOR_REDACTADO, obtener_logger
from dian_colombia.ubl_xml import NS

if TYPE_CHECKING:
    from cryptography.x509 import Certificate

LOG = obtener_logger(__name__)

URI_C14N = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
URI_SHA256 = "http://www.w3.org/2001/04/xmlenc#sha256"
URI_RSA_SHA256 = "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
URI_ENVELOPED = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
URI_SIGNED_PROPS = "http://uri.etsi.org/01903#SignedProperties"


class _LlaveFirmadoraProtocol(Protocol):
    def sign(self, data: bytes, padding: object, algorithm: object) -> bytes: ...


@dataclass(frozen=True)
class _ElementosFirmaXades:
    """Agrupa los bloques XML construidos para ensamblar la firma XAdES."""

    identificador_firma: str
    signed_info: ET.Element
    firma_base64: str
    key_info: ET.Element
    signed_properties: ET.Element


def _qname(prefijo: str, etiqueta: str) -> str:
    return f"{{{NS[prefijo]}}}{etiqueta}"


class EmpaquetadorZipDian:
    """Empaqueta un XML UBL 2.1 firmado en archivo ZIP y Base64 segun DIAN."""

    @staticmethod
    def empaquetar(xml_bytes: bytes, nombre_xml: str) -> tuple[bytes, str]:
        """Comprime el XML en un archivo ZIP y retorna binario y Base64.

        Args:
            xml_bytes: Contenido XML UBL 2.1 firmado o sin firma.
            nombre_xml: Nombre oficial del archivo XML dentro del ZIP.

        Returns:
            Tupla ``(contenido_zip_bytes, contenido_zip_base64)``.

        Raises:
            ErrorValidacionDian: Si falta el contenido XML o el nombre oficial.
        """
        if not xml_bytes or not nombre_xml:
            raise ErrorValidacionDian("Se requiere contenido XML y nombre oficial para empaquetar.")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archivo_zip:
            archivo_zip.writestr(nombre_xml, xml_bytes)
        zip_bytes = buffer.getvalue()
        return zip_bytes, base64.b64encode(zip_bytes).decode("ascii")


class FirmadorXadesEpes:
    """Firmador XAdES-EPES con certificado PKCS#12 (.p12 / .pfx) para DIAN Colombia."""

    def firmar_xml(
        self,
        xml_bytes: bytes,
        ruta_certificado: str,
        clave_certificado: str,
    ) -> bytes:
        """Inserta una firma digital XAdES-EPES valida sobre XML UBL 2.1.

        Args:
            xml_bytes: Documento XML UBL 2.1 sin firma.
            ruta_certificado: Ruta al archivo PKCS#12 (.p12 o .pfx).
            clave_certificado: Contrasena del archivo de certificado.

        Returns:
            Documento XML firmado serializado en UTF-8.

        Raises:
            ErrorValidacionDian: Si el certificado no existe, vencio o es invalido.
        """
        llave, certificado = self._cargar_certificado_p12(ruta_certificado, clave_certificado)
        self._validar_vigencia(certificado)
        raiz = ET.fromstring(xml_bytes)
        contenedor = self._ubicar_contenedor_firma(raiz)
        firma_elemento = self._construir_firma_xades(xml_bytes, llave, certificado)
        contenedor.append(firma_elemento)
        LOG.info(
            "xml_firmado_xades",
            ruta_certificado=ruta_certificado,
            clave_certificado=VALOR_REDACTADO,
        )
        return bytes(ET.tostring(raiz, encoding="utf-8", xml_declaration=True))

    @staticmethod
    def _cargar_certificado_p12(
        ruta: str,
        clave: str,
    ) -> tuple[_LlaveFirmadoraProtocol, Certificate]:
        if not ruta or not os.path.exists(ruta):
            raise ErrorValidacionDian(
                "No se encontro el certificado digital (.p12/.pfx) para firmar el XML.",
            )
        if not clave:
            raise ErrorValidacionDian(
                "Falta la contrasena del certificado digital (configure DIAN_CERT_PASSWORD).",
            )
        try:
            from cryptography.hazmat.primitives.serialization import pkcs12
        except ImportError as exc:
            raise ErrorValidacionDian(
                "Falta la libreria 'cryptography' para firma XAdES-EPES real. "
                "Instalela con: pip install cryptography",
            ) from exc
        with open(ruta, "rb") as archivo:
            crudo = archivo.read()
        try:
            llave, certificado, _cadena = pkcs12.load_key_and_certificates(
                crudo,
                clave.encode("utf-8"),
            )
        except ValueError as exc:
            raise ErrorValidacionDian(
                "No se pudo abrir el certificado .p12/.pfx. Verifique contrasena y formato.",
            ) from exc
        if llave is None or certificado is None:
            raise ErrorValidacionDian("El archivo PKCS#12 no contiene llave privada y certificado.")
        return llave, certificado

    @staticmethod
    def _validar_vigencia(certificado: Certificate) -> None:
        ahora_utc = datetime.now(UTC)
        inicio = certificado.not_valid_before_utc
        fin = certificado.not_valid_after_utc
        if ahora_utc < inicio or ahora_utc > fin:
            raise ErrorValidacionDian(
                f"El certificado digital no esta vigente "
                f"(valido de {inicio.date()} a {fin.date()}).",
            )

    @staticmethod
    def _ubicar_contenedor_firma(raiz: ET.Element) -> ET.Element:
        etiqueta_ext = _qname("ext", "ExtensionContent")
        contenedores = list(raiz.iter(etiqueta_ext))
        if len(contenedores) < 2:
            raise ErrorValidacionDian(
                "El XML UBL 2.1 no posee ExtensionContent reservado para firma."
            )
        return contenedores[1]

    def _construir_firma_xades(
        self,
        xml_bytes: bytes,
        llave: _LlaveFirmadoraProtocol,
        certificado: Certificate,
    ) -> ET.Element:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding

        identificador_firma = f"xmldsig-{uuid.uuid4()}"
        identificador_props = f"{identificador_firma}-signedprops"
        identificador_keyinfo = f"{identificador_firma}-keyinfo"

        cert_der = certificado.public_bytes(serialization.Encoding.DER)
        cert_base64 = base64.b64encode(cert_der).decode("ascii")
        cert_digest = _sha256_b64(cert_der)
        doc_digest = _sha256_b64(ET.canonicalize(xml_bytes).encode("utf-8"))

        signed_props = self._crear_signed_properties(identificador_props, certificado, cert_digest)
        props_digest = _sha256_b64(ET.canonicalize(ET.tostring(signed_props)).encode("utf-8"))
        key_info = self._crear_key_info(identificador_keyinfo, cert_base64)
        keyinfo_digest = _sha256_b64(ET.canonicalize(ET.tostring(key_info)).encode("utf-8"))

        signed_info = self._crear_signed_info(
            doc_digest,
            (identificador_keyinfo, keyinfo_digest),
            (identificador_props, props_digest),
        )
        c14n_signed_info = ET.canonicalize(ET.tostring(signed_info)).encode("utf-8")
        firma_raw = llave.sign(c14n_signed_info, padding.PKCS1v15(), hashes.SHA256())
        return self._ensamblar_elemento_firma(
            _ElementosFirmaXades(
                identificador_firma=identificador_firma,
                signed_info=signed_info,
                firma_base64=base64.b64encode(firma_raw).decode("ascii"),
                key_info=key_info,
                signed_properties=signed_props,
            ),
        )

    @staticmethod
    def _crear_signed_properties(
        props_id: str,
        certificado: Certificate,
        cert_digest: str,
    ) -> ET.Element:
        signed_props = ET.Element(_qname("xades", "SignedProperties"), {"Id": props_id})
        sig_props = ET.SubElement(signed_props, _qname("xades", "SignedSignatureProperties"))
        hora_firma = ET.SubElement(sig_props, _qname("xades", "SigningTime"))
        hora_firma.text = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        cert_cont = ET.SubElement(sig_props, _qname("xades", "SigningCertificate"))
        cert_nodo = ET.SubElement(cert_cont, _qname("xades", "Cert"))
        cert_digest_nodo = ET.SubElement(cert_nodo, _qname("xades", "CertDigest"))
        ET.SubElement(cert_digest_nodo, _qname("ds", "DigestMethod"), {"Algorithm": URI_SHA256})
        ET.SubElement(cert_digest_nodo, _qname("ds", "DigestValue")).text = cert_digest

        emisor_serial = ET.SubElement(cert_nodo, _qname("xades", "IssuerSerial"))
        ET.SubElement(
            emisor_serial,
            _qname("ds", "X509IssuerName"),
        ).text = certificado.issuer.rfc4514_string()
        ET.SubElement(
            emisor_serial,
            _qname("ds", "X509SerialNumber"),
        ).text = str(certificado.serial_number)

        politica = ET.SubElement(sig_props, _qname("xades", "SignaturePolicyIdentifier"))
        politica_id = ET.SubElement(politica, _qname("xades", "SignaturePolicyId"))
        sig_pol_id = ET.SubElement(politica_id, _qname("xades", "SigPolicyId"))
        ET.SubElement(sig_pol_id, _qname("xades", "Identifier")).text = POLITICA_FIRMA_DIAN_URL
        politica_hash = ET.SubElement(politica_id, _qname("xades", "SigPolicyHash"))
        ET.SubElement(politica_hash, _qname("ds", "DigestMethod"), {"Algorithm": URI_SHA256})
        ET.SubElement(
            politica_hash,
            _qname("ds", "DigestValue"),
        ).text = POLITICA_FIRMA_DIAN_HASH_SHA256
        return signed_props

    @staticmethod
    def _crear_key_info(keyinfo_id: str, cert_base64: str) -> ET.Element:
        key_info = ET.Element(_qname("ds", "KeyInfo"), {"Id": keyinfo_id})
        x509 = ET.SubElement(key_info, _qname("ds", "X509Data"))
        ET.SubElement(x509, _qname("ds", "X509Certificate")).text = cert_base64
        return key_info

    @staticmethod
    def _crear_signed_info(
        doc_digest: str,
        keyinfo_ref: tuple[str, str],
        props_ref: tuple[str, str],
    ) -> ET.Element:
        signed_info = ET.Element(_qname("ds", "SignedInfo"))
        ET.SubElement(signed_info, _qname("ds", "CanonicalizationMethod"), {"Algorithm": URI_C14N})
        ET.SubElement(signed_info, _qname("ds", "SignatureMethod"), {"Algorithm": URI_RSA_SHA256})

        ref_doc = ET.SubElement(signed_info, _qname("ds", "Reference"), {"URI": ""})
        transforms = ET.SubElement(ref_doc, _qname("ds", "Transforms"))
        ET.SubElement(transforms, _qname("ds", "Transform"), {"Algorithm": URI_ENVELOPED})
        ET.SubElement(ref_doc, _qname("ds", "DigestMethod"), {"Algorithm": URI_SHA256})
        ET.SubElement(ref_doc, _qname("ds", "DigestValue")).text = doc_digest

        ref_keyinfo = ET.SubElement(
            signed_info,
            _qname("ds", "Reference"),
            {"URI": f"#{keyinfo_ref[0]}"},
        )
        ET.SubElement(ref_keyinfo, _qname("ds", "DigestMethod"), {"Algorithm": URI_SHA256})
        ET.SubElement(ref_keyinfo, _qname("ds", "DigestValue")).text = keyinfo_ref[1]

        ref_props = ET.SubElement(
            signed_info,
            _qname("ds", "Reference"),
            {"Type": URI_SIGNED_PROPS, "URI": f"#{props_ref[0]}"},
        )
        ET.SubElement(ref_props, _qname("ds", "DigestMethod"), {"Algorithm": URI_SHA256})
        ET.SubElement(ref_props, _qname("ds", "DigestValue")).text = props_ref[1]
        return signed_info

    @staticmethod
    def _ensamblar_elemento_firma(elementos: _ElementosFirmaXades) -> ET.Element:
        firma = ET.Element(_qname("ds", "Signature"), {"Id": elementos.identificador_firma})
        firma.append(elementos.signed_info)
        valor_firma = ET.SubElement(
            firma,
            _qname("ds", "SignatureValue"),
            {"Id": f"{elementos.identificador_firma}-sigvalue"},
        )
        valor_firma.text = elementos.firma_base64
        firma.append(elementos.key_info)
        objeto = ET.SubElement(firma, _qname("ds", "Object"))
        qualifying = ET.SubElement(
            objeto,
            _qname("xades", "QualifyingProperties"),
            {"Target": f"#{elementos.identificador_firma}"},
        )
        qualifying.append(elementos.signed_properties)
        return firma


def _sha256_b64(datos: bytes) -> str:
    return base64.b64encode(hashlib.sha256(datos).digest()).decode("ascii")
