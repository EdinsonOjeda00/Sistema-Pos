"""Dominio normativo de Facturacion Electronica DIAN Colombia.

Implementa catalogos oficiales (Resolucion 000165 de 2023, Anexo Tecnico FE 1.9
y Anexo Tecnico Documento Equivalente POS 1.0), algoritmo DV NIT, CUFE/CUDE
SHA-384, SoftwareSecurityCode, QR oficial, modelos inmutables y puertos.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

ZONA_HORARIA_COLOMBIA = timezone(timedelta(hours=-5))
DECIMALES_DIAN = Decimal("0.01")
PESOS_NIT_DIAN = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)
NIT_DIAN_AUTORIDAD = "800197268"
CONSUMIDOR_FINAL_DOC = "222222222222"
CONSUMIDOR_FINAL_NOMBRE = "Consumidor Final"

POLITICA_FIRMA_DIAN_URL = (
    "https://facturaelectronica.dian.gov.co/politicadefirma/v2/politicadefirmav2.pdf"
)
POLITICA_FIRMA_DIAN_HASH_SHA256 = "dMoMvtcG5aIzgYo0tIsSQeVJBDnUnfSOfBpxXrmor0Y="


class TipoDocumentoDian(StrEnum):
    """Tipos de documento electronico soportados por el servicio DIAN."""

    FACTURA_ELECTRONICA = "Factura Electronica de Venta"
    EQUIVALENTE_POS = "Documento Equivalente Electronico POS"
    NOTA_CREDITO = "Nota Credito Electronica"
    NOTA_DEBITO = "Nota Debito Electronica"
    NOTA_AJUSTE_POS = "Nota de Ajuste Documento Equivalente POS"


class CodigoTipoDocumentoDian(StrEnum):
    """Codigos oficiales de tipo de documento segun Anexo Tecnico DIAN."""

    FACTURA_ELECTRONICA = "01"
    EQUIVALENTE_POS = "20"
    NOTA_CREDITO = "91"
    NOTA_DEBITO = "92"
    NOTA_AJUSTE_POS = "95"


class EstadoValidacionDian(StrEnum):
    """Estados permitidos en el ciclo de vida de validacion DIAN."""

    PENDIENTE = "Pendiente de emision"
    EMITIDO = "Emitido"
    EN_VALIDACION = "En validacion"
    VALIDADO = "Validado"
    RECHAZADO = "Rechazado"
    ANULADO = "Anulado"


class ModalidadDian(StrEnum):
    """Modalidades de operacion tributaria ante la DIAN."""

    SERVICIO_GRATUITO = "servicio_gratuito"
    SOFTWARE_PROPIO = "software_propio"
    PROVEEDOR_TECNOLOGICO = "proveedor_tecnologico"


class AmbienteDian(StrEnum):
    """Ambientes oficiales de operacion DIAN."""

    PRODUCCION = "1"
    HABILITACION = "2"


TIPOS_DOCUMENTO_DIAN = tuple(tipo.value for tipo in TipoDocumentoDian)

TIPOS_NOTA_DIAN = (
    TipoDocumentoDian.NOTA_CREDITO.value,
    TipoDocumentoDian.NOTA_DEBITO.value,
    TipoDocumentoDian.NOTA_AJUSTE_POS.value,
)

CODIGOS_TIPO_DOCUMENTO = {
    TipoDocumentoDian.FACTURA_ELECTRONICA.value: CodigoTipoDocumentoDian.FACTURA_ELECTRONICA.value,
    TipoDocumentoDian.EQUIVALENTE_POS.value: CodigoTipoDocumentoDian.EQUIVALENTE_POS.value,
    TipoDocumentoDian.NOTA_CREDITO.value: CodigoTipoDocumentoDian.NOTA_CREDITO.value,
    TipoDocumentoDian.NOTA_DEBITO.value: CodigoTipoDocumentoDian.NOTA_DEBITO.value,
    TipoDocumentoDian.NOTA_AJUSTE_POS.value: CodigoTipoDocumentoDian.NOTA_AJUSTE_POS.value,
}

ESTADOS_DIAN = tuple(estado.value for estado in EstadoValidacionDian)

MODALIDADES_DIAN = {
    ModalidadDian.SERVICIO_GRATUITO.value: "Servicio Gratuito DIAN (operacion asistida)",
    ModalidadDian.SOFTWARE_PROPIO.value: "Software Propio Habilitado DIAN",
    ModalidadDian.PROVEEDOR_TECNOLOGICO.value: "Proveedor Tecnologico Autorizado",
}

AMBIENTES_DIAN = {
    AmbienteDian.PRODUCCION.value: {
        "nombre": "Produccion",
        "wsdl": "https://vpfe.dian.gov.co/WcfDianCustomerServices.svc?wsdl",
        "endpoint": "https://vpfe.dian.gov.co/WcfDianCustomerServices.svc",
        "qr_base": "https://catalogo-vpfe.dian.gov.co/document/searchqr?documentkey=",
    },
    AmbienteDian.HABILITACION.value: {
        "nombre": "Habilitacion",
        "wsdl": "https://vpfe-hab.dian.gov.co/WcfDianCustomerServices.svc?wsdl",
        "endpoint": "https://vpfe-hab.dian.gov.co/WcfDianCustomerServices.svc",
        "qr_base": "https://catalogo-vpfe-hab.dian.gov.co/document/searchqr?documentkey=",
    },
}

TIPOS_IDENTIFICACION_DIAN = {
    "RC": "11",
    "TI": "12",
    "CC": "13",
    "TE": "21",
    "CE": "22",
    "NIT": "31",
    "PAS": "41",
    "PASAPORTE": "41",
    "DIE": "42",
    "PEP": "47",
    "PPT": "48",
    "NIT_EXT": "50",
    "NUIP": "91",
}

TRIBUTOS_DIAN = {
    "01": "IVA",
    "02": "IC",
    "03": "ICA",
    "04": "INC",
    "05": "ReteIVA",
    "06": "ReteRenta",
    "07": "ReteICA",
    "22": "Bolsas",
    "34": "IBUI",
    "35": "IBUA",
    "ZZ": "No aplica",
}

MEDIOS_PAGO_DIAN = {
    "Efectivo": "10",
    "Transferencia": "42",
    "Nequi": "ZZZ",
    "Daviplata": "ZZZ",
    "Tarjeta": "48",
    "Tarjeta Credito": "48",
    "Tarjeta Debito": "49",
    "Credito": "1",
    "Otros": "ZZZ",
}

CONCEPTOS_NOTA_CREDITO = {
    "1": "Devolucion parcial de los bienes y/o no aceptacion parcial del servicio",
    "2": "Anulacion de factura electronica",
    "3": "Rebaja o descuento parcial o total",
    "4": "Ajuste de precio",
    "5": "Descuento comercial por pronto pago",
    "6": "Descuento comercial por volumen de ventas",
}

CONCEPTOS_NOTA_DEBITO = {
    "1": "Intereses",
    "2": "Gastos por cobrar",
    "3": "Cambio del valor",
    "4": "Otros",
}

RESPONSABILIDADES_FISCALES_DIAN = {
    "O-13": "Gran contribuyente",
    "O-15": "Autorretenedor",
    "O-23": "Agente de retencion IVA",
    "O-47": "Regimen simple de tributacion - SIMPLE",
    "R-99-PN": "No aplica - Otros",
}

UNIDADES_MEDIDA_DIAN = {
    "unidad": "94",
    "unidades": "94",
    "und": "94",
    "pieza": "H87",
    "caja": "BX",
    "kilogramo": "KGM",
    "kg": "KGM",
    "metro": "MTR",
    "m": "MTR",
    "litro": "LTR",
    "l": "LTR",
    "servicio": "E48",
}

ValorNumerico = Decimal | int | float | str | None


@dataclass(frozen=True)
class ConfiguracionEmisorDian:
    """Parametros del Obligado a Facturar Electronicamente (sin secretos en claro).

    Attributes:
        razon_social: Razon social registrada ante la DIAN.
        nombre_comercial: Nombre comercial del establecimiento.
        nit: Numero de Identificacion Tributaria sin o con DV.
        dv: Digito de verificacion calculado para el NIT.
        direccion: Direccion fiscal del emisor.
        ciudad: Ciudad del emisor.
        departamento: Departamento del emisor.
        correo: Correo electronico de facturacion.
        telefono: Telefono de contacto.
        codigo_municipio: Codigo DANE del municipio.
        codigo_departamento: Codigo DANE del departamento.
        tipo_organizacion: Codigo de tipo de organizacion juridica.
        tipo_identificacion: Codigo de documento de identificacion DIAN.
        regimen: Descripcion del regimen tributario.
        responsabilidades: Responsabilidades fiscales del emisor.
        modalidad: Modalidad de emision configurada.
        ambiente: Codigo de ambiente DIAN ("1" produccion, "2" habilitacion).
        prefijo: Prefijo por defecto de facturacion electronica.
        resolucion: Numero de resolucion autorizada por la DIAN.
        fecha_inicio_resolucion: Fecha inicial de vigencia de la resolucion.
        fecha_fin_resolucion: Fecha final de vigencia de la resolucion.
        rango_desde: Consecutivo inicial autorizado.
        rango_hasta: Consecutivo final autorizado.
        software_id: Identificador del software habilitado ante la DIAN.
        test_set_id: Identificador del set de pruebas de habilitacion.
        certificado_ruta: Ruta local al archivo PKCS#12 (.p12 o .pfx).
    """

    razon_social: str
    nombre_comercial: str
    nit: str
    dv: str
    direccion: str
    ciudad: str
    departamento: str
    correo: str
    telefono: str = ""
    codigo_municipio: str = "11001"
    codigo_departamento: str = "11"
    tipo_organizacion: str = "1"
    tipo_identificacion: str = "31"
    regimen: str = "Responsable de IVA"
    responsabilidades: str = "R-99-PN"
    modalidad: str = ModalidadDian.SERVICIO_GRATUITO.value
    ambiente: str = AmbienteDian.HABILITACION.value
    prefijo: str = "FE"
    resolucion: str = ""
    fecha_inicio_resolucion: str = ""
    fecha_fin_resolucion: str = ""
    rango_desde: int = 1
    rango_hasta: int = 5000
    software_id: str = ""
    test_set_id: str = ""
    certificado_ruta: str = ""


@dataclass(frozen=True)
class DatosTerceroDian:
    """Datos fiscales del adquirente para generacion UBL 2.1.

    Attributes:
        nombre: Nombre completo o razon social del adquirente.
        identificacion: Numero de documento de identificacion.
        tipo_identificacion: Codigo DIAN de tipo de identificacion.
        dv: Digito de verificacion cuando aplica NIT.
        tipo_organizacion: Tipo de organizacion ("1" juridica, "2" natural).
        responsabilidades: Responsabilidades fiscales del adquirente.
        correo: Correo electronico para recepcion del documento.
        direccion: Direccion del adquirente.
        ciudad: Ciudad del adquirente.
        telefono: Telefono del adquirente.
    """

    nombre: str
    identificacion: str
    tipo_identificacion: str = "13"
    dv: str = ""
    tipo_organizacion: str = "2"
    responsabilidades: str = "R-99-PN"
    correo: str = ""
    direccion: str = ""
    ciudad: str = ""
    telefono: str = ""


@dataclass(frozen=True)
class LineaDocumentoDian:
    """Linea gravada o exenta de un documento electronico DIAN.

    Attributes:
        numero_linea: Numero secuencial de la linea dentro del documento.
        codigo: Codigo interno o SKU del producto o servicio.
        descripcion: Descripcion comercial del item.
        unidad_codigo: Codigo de unidad de medida UN/ECE Rec 20.
        cantidad: Cantidad facturada con dos decimales.
        precio_unitario: Precio unitario base antes de impuestos.
        descuento_valor: Valor total de descuento aplicado en la linea.
        subtotal: Valor neto gravable de la linea.
        impuesto_codigo: Codigo oficial del tributo DIAN.
        impuesto_tarifa: Tarifa porcentual del tributo.
        impuesto_valor: Importe liquidado del tributo.
        total_linea: Valor total de la linea incluyendo tributo.
    """

    numero_linea: int
    codigo: str
    descripcion: str
    unidad_codigo: str
    cantidad: Decimal
    precio_unitario: Decimal
    descuento_valor: Decimal
    subtotal: Decimal
    impuesto_codigo: str
    impuesto_tarifa: Decimal
    impuesto_valor: Decimal
    total_linea: Decimal


@dataclass(frozen=True)
class ReferenciaDocumentoDian:
    """Referencia obligatoria al documento original para notas electronicas.

    Attributes:
        numero_original: Numero completo del documento referenciado.
        cufe_original: CUFE o CUDE del documento referenciado.
        fecha_original: Fecha de emision del documento original.
        codigo_concepto: Codigo oficial DIAN del concepto de la nota.
        motivo: Justificacion descriptiva de la nota.
    """

    numero_original: str
    cufe_original: str
    fecha_original: str
    codigo_concepto: str
    motivo: str


@dataclass(frozen=True)
class DatosCalculoCufe:
    """Entrada estructurada para calculo exacto SHA-384 de CUFE o CUDE.

    Attributes:
        numero_documento: Numero completo con prefijo del documento.
        fecha_emision: Fecha de emision en formato YYYY-MM-DD.
        hora_emision: Hora de emision con desplazamiento -05:00.
        valor_bruto: Subtotal base de la operacion.
        valor_iva: Total liquidado de IVA (01).
        valor_inc: Total liquidado de INC (04).
        valor_ica: Total liquidado de ICA (03).
        valor_total: Valor total a pagar del documento.
        nit_emisor: NIT del obligado a facturar.
        identificacion_adquirente: Identificacion del adquirente.
        clave_control: Clave tecnica (01) o PIN de software (20/91/92/95).
        tipo_ambiente: Ambiente DIAN ("1" o "2").
    """

    numero_documento: str
    fecha_emision: str
    hora_emision: str
    valor_bruto: Decimal
    valor_iva: Decimal
    valor_inc: Decimal
    valor_ica: Decimal
    valor_total: Decimal
    nit_emisor: str
    identificacion_adquirente: str
    clave_control: str
    tipo_ambiente: str


@dataclass(frozen=True)
class DatosQrDian:
    """Datos requeridos en el bloque QR de la representacion grafica DIAN.

    Attributes:
        numero_documento: Numero completo con prefijo.
        fecha_emision: Fecha de emision YYYY-MM-DD.
        hora_emision: Hora de emision HH:MM:SS-05:00.
        nit_emisor: NIT del emisor.
        identificacion_adquirente: Documento del adquirente.
        valor_bruto: Valor base sin impuestos.
        valor_iva: Valor total de IVA.
        valor_otros_impuestos: Valor acumulado de otros tributos.
        valor_total: Valor total del documento.
        codigo_unico: CUFE o CUDE calculado.
        tipo_ambiente: Codigo de ambiente DIAN.
        es_cude: Indica si el codigo unico corresponde a CUDE.
    """

    numero_documento: str
    fecha_emision: str
    hora_emision: str
    nit_emisor: str
    identificacion_adquirente: str
    valor_bruto: Decimal
    valor_iva: Decimal
    valor_otros_impuestos: Decimal
    valor_total: Decimal
    codigo_unico: str
    tipo_ambiente: str
    es_cude: bool = False


@dataclass(frozen=True)
class DocumentoElectronicoDian:
    """Representacion completa de un documento electronico listo para UBL 2.1.

    Attributes:
        tipo_documento: Nombre oficial del tipo de documento.
        codigo_tipo: Codigo numerico DIAN (01, 20, 91, 92, 95).
        prefijo: Prefijo autorizado del documento.
        numero_consecutivo: Numero consecutivo sin prefijo.
        fecha_emision: Fecha de emision YYYY-MM-DD.
        hora_emision: Hora de emision con zona horaria Colombia.
        fecha_vencimiento: Fecha de vencimiento YYYY-MM-DD.
        moneda: Codigo ISO de moneda.
        forma_pago: Forma de pago DIAN ("1" contado, "2" credito).
        medio_pago: Codigo DIAN de medio de pago.
        emisor: Configuracion fiscal del emisor.
        adquirente: Datos fiscales del adquirente.
        lineas: Tupla inmutable de lineas de detalle.
        subtotal: Total base gravable antes de tributos.
        descuento_total: Suma de descuentos por linea.
        valor_iva: Suma total de IVA.
        valor_inc: Suma total de INC.
        valor_ica: Suma total de ICA.
        total: Valor total del documento.
        cufe: Codigo unico CUFE o CUDE SHA-384.
        software_security_code: Huella SHA-384 del software.
        qr_texto: Texto completo para codificacion QR.
        qr_url: URL oficial de consulta VPFE DIAN.
        referencia: Referencia a documento padre cuando es nota.
        observaciones: Notas comerciales adicionales.
    """

    tipo_documento: str
    codigo_tipo: str
    prefijo: str
    numero_consecutivo: str
    fecha_emision: str
    hora_emision: str
    fecha_vencimiento: str
    moneda: str
    forma_pago: str
    medio_pago: str
    emisor: ConfiguracionEmisorDian
    adquirente: DatosTerceroDian
    lineas: tuple[LineaDocumentoDian, ...]
    subtotal: Decimal
    descuento_total: Decimal
    valor_iva: Decimal
    valor_inc: Decimal
    valor_ica: Decimal
    total: Decimal
    cufe: str
    software_security_code: str
    qr_texto: str
    qr_url: str
    referencia: ReferenciaDocumentoDian | None = None
    observaciones: str = ""

    @property
    def numero_completo(self) -> str:
        """Combina prefijo y numero consecutivo sin separador."""
        return f"{self.prefijo}{self.numero_consecutivo}"

    @property
    def es_documento_cude(self) -> bool:
        """Indica si el documento utiliza algoritmo CUDE en lugar de CUFE."""
        return self.codigo_tipo in ("20", "91", "92", "95")

    @property
    def usa_cude(self) -> bool:
        """Alias compatible hacia atras de ``es_documento_cude``."""
        return self.es_documento_cude


@dataclass(frozen=True)
class RespuestaTransmisionDian:
    """Respuesta estructurada de transmision o consulta ante DIAN o Proveedor.

    Attributes:
        exitoso: Indica si la comunicacion fue procesada correctamente.
        es_valido: Indica aprobacion tributaria definitiva por la DIAN.
        codigo_estado: Codigo de respuesta retornado por el servicio.
        descripcion_estado: Descripcion breve del estado retornado.
        mensaje_estado: Mensaje detallado de validacion o error.
        track_id: Identificador de seguimiento (ZipKey o CUFE).
        errores: Lista inmutable de reglas o errores reportados.
        xml_respuesta: Contenido XML crudo de la respuesta.
        fecha_validacion: Marca de tiempo cuando es validado oficialmente.
    """

    exitoso: bool
    es_valido: bool
    codigo_estado: str
    descripcion_estado: str
    mensaje_estado: str
    track_id: str = ""
    errores: tuple[str, ...] = field(default_factory=tuple)
    xml_respuesta: str = ""
    fecha_validacion: str = ""


@runtime_checkable
class PuertoFirmadorDian(Protocol):
    """Puerto de firma digital XAdES-EPES sobre XML UBL 2.1."""

    def firmar_xml(
        self,
        xml_bytes: bytes,
        ruta_certificado: str,
        clave_certificado: str,
    ) -> bytes:
        """Firma digitalmente un documento XML UBL 2.1.

        Args:
            xml_bytes: Contenido XML UBL 2.1 sin firma.
            ruta_certificado: Ruta al archivo PKCS#12 (.p12 o .pfx).
            clave_certificado: Contrasena de acceso al certificado.

        Returns:
            Documento XML firmado en UTF-8.
        """
        ...


@runtime_checkable
class PuertoTransmisionDian(Protocol):
    """Puerto de transmision y consulta ante DIAN o Proveedor Tecnologico."""

    def transmitir(
        self,
        nombre_zip: str,
        contenido_zip_b64: str,
        opciones: Mapping[str, Any],
    ) -> RespuestaTransmisionDian:
        """Transmite un paquete ZIP firmado al servicio DIAN o proveedor.

        Args:
            nombre_zip: Nombre oficial del archivo ZIP.
            contenido_zip_b64: Contenido binario del ZIP codificado en Base64.
            opciones: Parametros adicionales de envio (por ejemplo ``test_set_id``).

        Returns:
            Respuesta estructurada de la transmision.
        """
        ...

    def consultar_estado(
        self,
        track_id: str,
        es_zip: bool = False,
    ) -> RespuestaTransmisionDian:
        """Consulta el estado de validacion por CUFE o ZipKey.

        Args:
            track_id: Identificador CUFE/CUDE o ZipKey de rastreo.
            es_zip: Indica si el identificador corresponde a un paquete ZIP.

        Returns:
            Respuesta estructurada con el estado actualizado.
        """
        ...


def limpiar_nit(valor: str) -> str:
    """Extrae solo los digitos del NIT o documento sin guion ni DV final.

    Args:
        valor: Cadena original del NIT o identificacion.

    Returns:
        Digitos numericos limpios antes de un posible guion.
    """
    texto = (valor or "").strip()
    if "-" in texto:
        texto = texto.split("-", 1)[0]
    return re.sub(r"\D", "", texto)


def calcular_dv_nit(nit: str) -> str:
    """Calcula el Digito de Verificacion (DV) oficial del NIT colombiano.

    Args:
        nit: Numero de identificacion tributaria.

    Returns:
        Digito de verificacion de un solo caracter.

    Raises:
        ValueError: Si el NIT esta vacio o supera 15 digitos.
    """
    digitos = limpiar_nit(nit)
    if not digitos or len(digitos) > len(PESOS_NIT_DIAN):
        raise ValueError("NIT invalido para calculo de digito de verificacion.")
    suma = sum(
        int(caracter) * peso
        for caracter, peso in zip(reversed(digitos), PESOS_NIT_DIAN, strict=False)
    )
    residuo = suma % 11
    return str(residuo) if residuo in (0, 1) else str(11 - residuo)


def calcular_dv_seguro(nit: str) -> str:
    """Calcula el DV del NIT devolviendo cadena vacia si el NIT es invalido.

    Args:
        nit: Numero de identificacion tributaria.

    Returns:
        Digito de verificacion o cadena vacia si no es valido.
    """
    try:
        return calcular_dv_nit(nit)
    except ValueError:
        return ""


def es_nit_dv_valido(nit: str, dv: str) -> bool:
    """Valida si el DV corresponde matematicamente al NIT colombiano.

    Args:
        nit: Numero de identificacion tributaria.
        dv: Digito de verificacion suministrado.

    Returns:
        True si el DV coincide con el algoritmo modulo 11 oficial.
    """
    dv_limpio = re.sub(r"\D", "", str(dv or ""))
    if len(dv_limpio) != 1:
        return False
    try:
        return calcular_dv_nit(nit) == dv_limpio
    except ValueError:
        return False


def validar_nit_dv(nit: str, dv: str) -> bool:
    """Alias compatible hacia atras de ``es_nit_dv_valido``.

    Args:
        nit: Numero de identificacion tributaria.
        dv: Digito de verificacion suministrado.

    Returns:
        True si el DV es valido para el NIT.
    """
    return es_nit_dv_valido(nit, dv)


def monto_dian(valor: ValorNumerico) -> Decimal:
    """Cuantiza un importe a exactamente 2 decimales con redondeo HALF_UP.

    Args:
        valor: Valor numerico o cadena convertible a Decimal.

    Returns:
        Importe cuantizado con dos posiciones decimales.
    """
    return Decimal(str(valor or 0)).quantize(DECIMALES_DIAN, rounding=ROUND_HALF_UP)


def formatear_monto_dian(valor: ValorNumerico) -> str:
    """Formatea un importe en cadena fija de 2 decimales con punto decimal.

    Args:
        valor: Valor numerico o cadena convertible a Decimal.

    Returns:
        Representacion textual con exactamente dos decimales.
    """
    return f"{monto_dian(valor):.2f}"


def fecha_hora_colombia(instante: datetime | None = None) -> tuple[str, str]:
    """Retorna fecha YYYY-MM-DD y hora HH:MM:SS-05:00 en zona America/Bogota.

    Args:
        instante: Fecha y hora opcional a convertir; por defecto usa la actual.

    Returns:
        Tupla ``(fecha_iso, hora_colombia)``.
    """
    momento = instante or datetime.now(ZONA_HORARIA_COLOMBIA)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=ZONA_HORARIA_COLOMBIA)
    else:
        momento = momento.astimezone(ZONA_HORARIA_COLOMBIA)
    return momento.strftime("%Y-%m-%d"), momento.strftime("%H:%M:%S-05:00")


def ahora_colombia() -> str:
    """Marca temporal legible YYYY-MM-DD HH:MM:SS en zona horaria Colombia.

    Returns:
        Marca de tiempo formateada sin zona horaria.
    """
    fecha, hora = fecha_hora_colombia()
    return f"{fecha} {hora[:8]}"


def resolver_codigo_identificacion(tipo: str) -> str:
    """Traduce abreviatura local (CC, NIT, PPT...) al codigo oficial Tabla 13.2.1.

    Args:
        tipo: Nombre o codigo de tipo de identificacion.

    Returns:
        Codigo numerico oficial DIAN de dos digitos.
    """
    limpio = (tipo or "").strip().upper()
    if limpio in TIPOS_IDENTIFICACION_DIAN.values():
        return limpio
    return TIPOS_IDENTIFICACION_DIAN.get(limpio, "13")


def resolver_codigo_unidad(unidad: str) -> str:
    """Traduce unidad comercial a codigo estandar UN/ECE Rec 20 exigido por DIAN.

    Args:
        unidad: Nombre comun o codigo UN/ECE de unidad de medida.

    Returns:
        Codigo estandar UN/ECE Rec 20.
    """
    clave = (unidad or "").strip().lower()
    if len(clave) in (2, 3) and clave.upper() in UNIDADES_MEDIDA_DIAN.values():
        return clave.upper()
    return UNIDADES_MEDIDA_DIAN.get(clave, "94")


def resolver_medio_pago(medio: str) -> str:
    """Traduce medio de pago comercial al codigo oficial DIAN Tabla 13.3.4.2.

    Args:
        medio: Nombre comercial o codigo DIAN del medio de pago.

    Returns:
        Codigo oficial DIAN de medio de pago.
    """
    limpio = (medio or "").strip()
    if limpio in MEDIOS_PAGO_DIAN.values():
        return limpio
    return MEDIOS_PAGO_DIAN.get(limpio, "ZZZ")


def calcular_cufe(datos: DatosCalculoCufe) -> str:
    """Calcula CUFE/CUDE SHA-384 (96 hex) conforme al Anexo Tecnico DIAN 1.9/1.0.

    Args:
        datos: Estructura con importes, identificadores y clave tecnica o PIN.

    Returns:
        Huella hexadecimal SHA-384 de 96 caracteres.
    """
    nit_emisor = limpiar_nit(datos.nit_emisor)
    num_adquirente = limpiar_nit(datos.identificacion_adquirente) or CONSUMIDOR_FINAL_DOC
    cadena = (
        f"{datos.numero_documento}"
        f"{datos.fecha_emision}"
        f"{datos.hora_emision}"
        f"{formatear_monto_dian(datos.valor_bruto)}"
        f"01{formatear_monto_dian(datos.valor_iva)}"
        f"04{formatear_monto_dian(datos.valor_inc)}"
        f"03{formatear_monto_dian(datos.valor_ica)}"
        f"{formatear_monto_dian(datos.valor_total)}"
        f"{nit_emisor}"
        f"{num_adquirente}"
        f"{datos.clave_control}"
        f"{datos.tipo_ambiente}"
    )
    return hashlib.sha384(cadena.encode("utf-8")).hexdigest()


def calcular_cude(datos: DatosCalculoCufe) -> str:
    """Calcula CUDE SHA-384 (96 hex) para NC, ND y Documento Equivalente POS.

    Args:
        datos: Estructura con importes, identificadores y PIN del software.

    Returns:
        Huella hexadecimal SHA-384 de 96 caracteres.
    """
    return calcular_cufe(datos)


def calcular_software_security_code(
    software_id: str,
    pin: str,
    numero_documento: str,
) -> str:
    """Calcula SoftwareSecurityCode = SHA-384(SoftwareID + PIN + Numero).

    Args:
        software_id: Identificador del software DIAN.
        pin: PIN de seguridad del software.
        numero_documento: Numero completo del documento.

    Returns:
        Huella SHA-384 hexadecimal.
    """
    crudo = f"{software_id}{pin}{numero_documento}"
    return hashlib.sha384(crudo.encode("utf-8")).hexdigest()


def construir_url_qr(codigo_unico: str, tipo_ambiente: str = "2") -> str:
    """Construye la URL oficial del Catalogo VPFE DIAN para el codigo QR.

    Args:
        codigo_unico: CUFE o CUDE calculado.
        tipo_ambiente: Ambiente DIAN ("1" o "2").

    Returns:
        URL completa para consulta del documento en VPFE DIAN.
    """
    info = AMBIENTES_DIAN.get(str(tipo_ambiente), AMBIENTES_DIAN["2"])
    base_qr = info["qr_base"]
    return f"{base_qr}{codigo_unico}"


def construir_texto_qr(datos: DatosQrDian) -> str:
    """Construye el bloque de texto estandar del codigo QR de la DIAN.

    Args:
        datos: Datos resumidos del documento para el bloque QR.

    Returns:
        Bloque de texto multilinea estandar DIAN.
    """
    etiqueta = "CUDE" if datos.es_cude else "CUFE"
    url = construir_url_qr(datos.codigo_unico, datos.tipo_ambiente)
    lineas = [
        f"NumFac: {datos.numero_documento}",
        f"FecFac: {datos.fecha_emision}",
        f"HorFac: {datos.hora_emision}",
        f"NitFac: {limpiar_nit(datos.nit_emisor)}",
        f"DocAdq: {limpiar_nit(datos.identificacion_adquirente) or CONSUMIDOR_FINAL_DOC}",
        f"ValFac: {formatear_monto_dian(datos.valor_bruto)}",
        f"ValIva: {formatear_monto_dian(datos.valor_iva)}",
        f"ValOtroIm: {formatear_monto_dian(datos.valor_otros_impuestos)}",
        f"ValTolFac: {formatear_monto_dian(datos.valor_total)}",
        f"{etiqueta}: {datos.codigo_unico}",
        url,
    ]
    return "\n".join(lineas)


def construir_nombre_archivo_dian(
    codigo_tipo: str,
    nit_emisor: str,
    consecutivo: int,
    anio_2d: str = "",
) -> tuple[str, str]:
    """Retorna ``(nombre_xml, nombre_zip)`` con la nomenclatura oficial DIAN.

    Args:
        codigo_tipo: Codigo numerico DIAN del documento.
        nit_emisor: NIT del obligado a facturar.
        consecutivo: Numero entero consecutivo del documento.
        anio_2d: Dos ultimos digitos del anio opcional.

    Returns:
        Tupla con el nombre del archivo XML y del archivo ZIP.
    """
    prefijos = {"01": "fv", "20": "eq", "91": "nc", "92": "nd", "95": "na"}
    prefijo = prefijos.get(codigo_tipo, "fv")
    nit10 = limpiar_nit(nit_emisor).zfill(10)[-10:]
    anio = anio_2d or fecha_hora_colombia()[0][2:4]
    secuencia_hex = f"{int(consecutivo):08x}"[-8:]
    base = f"{nit10}000{anio}{secuencia_hex}"
    return f"{prefijo}{base}.xml", f"z{base}.zip"


def catalogos_dian_como_dict() -> dict[str, Any]:
    """Expone los catalogos oficiales DIAN en formato serializable para la API.

    Returns:
        Diccionario con todos los catalogos tributarios oficiales.
    """
    return {
        "tipos_documento": CODIGOS_TIPO_DOCUMENTO,
        "estados": list(ESTADOS_DIAN),
        "modalidades": MODALIDADES_DIAN,
        "ambientes": AMBIENTES_DIAN,
        "tipos_identificacion": TIPOS_IDENTIFICACION_DIAN,
        "tributos": TRIBUTOS_DIAN,
        "medios_pago": MEDIOS_PAGO_DIAN,
        "conceptos_nota_credito": CONCEPTOS_NOTA_CREDITO,
        "conceptos_nota_debito": CONCEPTOS_NOTA_DEBITO,
        "responsabilidades_fiscales": RESPONSABILIDADES_FISCALES_DIAN,
        "unidades_medida": UNIDADES_MEDIDA_DIAN,
    }
