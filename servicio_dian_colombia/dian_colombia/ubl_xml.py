"""Generador y verificador XML UBL 2.1 conforme a los Anexos Tecnicos DIAN Colombia.

Soporta Factura Electronica de Venta (01), Documento Equivalente Electronico POS (20),
Nota Credito Electronica (91), Nota Debito Electronica (92), Nota de Ajuste POS (95),
asi como lectura de AttachedDocument y ApplicationResponse oficiales.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from dian_colombia.dominio import (
    NIT_DIAN_AUTORIDAD,
    TRIBUTOS_DIAN,
    ConfiguracionEmisorDian,
    DocumentoElectronicoDian,
    LineaDocumentoDian,
    formatear_monto_dian,
    limpiar_nit,
)
from dian_colombia.errores import ErrorValidacionDian

NS = {
    "inv": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cn": "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2",
    "dn": "urn:oasis:names:specification:ubl:schema:xsd:DebitNote-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
    "sts": "dian:gov:co:facturaelectronica:Structures-2-1",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
    "xades": "http://uri.etsi.org/01903/v1.3.2#",
    "xades141": "http://uri.etsi.org/01903/v1.4.1#",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}

PERFIL_POR_TIPO = {
    "01": ("10", "DIAN 2.1: Factura Electronica de Venta"),
    "20": (
        "20",
        "DIAN 2.1: documento equivalente electronico del tipo tiquete de "
        "maquina registradora con sistema P.O.S.",
    ),
    "91": ("20", "DIAN 2.1: Nota Credito de Factura Electronica de Venta"),
    "92": ("30", "DIAN 2.1: Nota Debito de Factura Electronica de Venta"),
    "95": ("20", "DIAN 2.1: Nota de ajuste al documento equivalente electronico"),
}

for _prefijo, _uri in NS.items():
    ET.register_namespace(_prefijo, _uri)


def _tag(prefijo: str, local: str) -> str:
    return f"{{{NS[prefijo]}}}{local}"


def _sub(
    padre: ET.Element,
    qname: str,
    texto: str = "",
    attrs: Mapping[str, str] | None = None,
) -> ET.Element:
    prefijo, local = qname.split(":", 1)
    elemento = ET.SubElement(padre, _tag(prefijo, local), dict(attrs or {}))
    if texto != "":
        elemento.text = str(texto)
    return elemento


def generar_xml_ubl(documento: DocumentoElectronicoDian) -> bytes:
    """Orquesta la construccion del XML UBL 2.1 sin firma (listo para XAdES-EPES).

    Args:
        documento: Modelo completo de documento electronico validado.

    Returns:
        Documento XML UBL 2.1 serializado en UTF-8 con declaracion XML.
    """
    raiz, prefijo_raiz = _crear_raiz_ubl(documento)
    _agregar_extensiones_dian(raiz, documento)
    _agregar_encabezado(raiz, documento)
    _agregar_referencias_nota(raiz, documento)
    _agregar_emisor(raiz, documento)
    _agregar_adquirente(raiz, documento)
    _agregar_medios_pago(raiz, documento)
    _agregar_impuestos_globales(raiz, documento)
    _agregar_totales_monetarios(raiz, documento)
    _agregar_lineas(raiz, documento)
    ET.indent(raiz, space="  ")
    return _serializar_ubl_sin_estado_global(raiz, prefijo_raiz)


def _crear_raiz_ubl(documento: DocumentoElectronicoDian) -> tuple[ET.Element, str]:
    mapa = {"91": ("cn", "CreditNote"), "95": ("cn", "CreditNote"), "92": ("dn", "DebitNote")}
    prefijo, nombre = mapa.get(documento.codigo_tipo, ("inv", "Invoice"))
    return ET.Element(_tag(prefijo, nombre)), prefijo


def _serializar_ubl_sin_estado_global(raiz: ET.Element, prefijo_raiz: str) -> bytes:
    crudo = ET.tostring(raiz, encoding="utf-8", xml_declaration=True).decode("utf-8")
    nombre = _nombre_local(raiz.tag)
    uri = NS[prefijo_raiz]
    crudo = crudo.replace(f' xmlns:{prefijo_raiz}="{uri}"', "", 1)
    crudo = crudo.replace(f"<{prefijo_raiz}:{nombre} ", f'<{nombre} xmlns="{uri}" ', 1)
    crudo = crudo.replace(f"</{prefijo_raiz}:{nombre}>", f"</{nombre}>")
    return bytes(crudo.encode("utf-8"))


def _agregar_extensiones_dian(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    extensiones = _sub(raiz, "ext:UBLExtensions")
    ext_dian = _sub(extensiones, "ext:UBLExtension")
    contenido = _sub(ext_dian, "ext:ExtensionContent")
    dian_ext = _sub(contenido, "sts:DianExtensions")

    if documento.codigo_tipo in ("01", "20"):
        _agregar_control_numeracion(dian_ext, documento)

    fuente = _sub(dian_ext, "sts:InvoiceSource")
    _sub(
        fuente,
        "cbc:IdentificationCode",
        "CO",
        {
            "listAgencyID": "6",
            "listAgencyName": "United Nations Economic Commission for Europe",
            "listSchemeURI": (
                "urn:oasis:names:specification:ubl:codelist:gc:CountryIdentificationCode-2.1"
            ),
        },
    )
    _agregar_proveedor_software(dian_ext, documento)
    _sub(dian_ext, "sts:QRCode", documento.qr_texto)

    # Segunda extension reservada para insertar ds:Signature en la firma XAdES-EPES.
    ext_firma = _sub(extensiones, "ext:UBLExtension")
    _sub(ext_firma, "ext:ExtensionContent")


def _agregar_control_numeracion(
    dian_ext: ET.Element,
    documento: DocumentoElectronicoDian,
) -> None:
    control = _sub(dian_ext, "sts:InvoiceControl")
    _sub(control, "sts:InvoiceAuthorization", documento.emisor.resolucion or "18760000001")
    periodo = _sub(control, "sts:AuthorizationPeriod")
    _sub(
        periodo,
        "cbc:StartDate",
        documento.emisor.fecha_inicio_resolucion or documento.fecha_emision,
    )
    _sub(
        periodo,
        "cbc:EndDate",
        documento.emisor.fecha_fin_resolucion or documento.fecha_emision,
    )
    rango = _sub(control, "sts:AuthorizedInvoices")
    _sub(rango, "sts:Prefix", documento.prefijo)
    _sub(rango, "sts:From", str(documento.emisor.rango_desde))
    _sub(rango, "sts:To", str(documento.emisor.rango_hasta))


def _agregar_proveedor_software(
    dian_ext: ET.Element,
    documento: DocumentoElectronicoDian,
) -> None:
    agencia = "CO, DIAN (Direccion de Impuestos y Aduanas Nacionales)"
    proveedor = _sub(dian_ext, "sts:SoftwareProvider")
    _sub(
        proveedor,
        "sts:ProviderID",
        limpiar_nit(documento.emisor.nit),
        {
            "schemeAgencyID": "195",
            "schemeAgencyName": agencia,
            "schemeID": documento.emisor.dv,
            "schemeName": documento.emisor.tipo_identificacion,
        },
    )
    _sub(
        proveedor,
        "sts:SoftwareID",
        documento.emisor.software_id or "PENDIENTE-HABILITACION",
        {"schemeAgencyID": "195", "schemeAgencyName": agencia},
    )
    _sub(
        dian_ext,
        "sts:SoftwareSecurityCode",
        documento.software_security_code,
        {"schemeAgencyID": "195", "schemeAgencyName": agencia},
    )
    autoridad = _sub(dian_ext, "sts:AuthorizationProvider")
    _sub(
        autoridad,
        "sts:AuthorizationProviderID",
        NIT_DIAN_AUTORIDAD,
        {
            "schemeAgencyID": "195",
            "schemeAgencyName": agencia,
            "schemeID": "4",
            "schemeName": "31",
        },
    )


def _agregar_encabezado(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    custom_id, profile_id = PERFIL_POR_TIPO.get(documento.codigo_tipo, PERFIL_POR_TIPO["01"])
    esquema_uuid = "CUDE-SHA384" if documento.es_documento_cude else "CUFE-SHA384"
    _sub(raiz, "cbc:UBLVersionID", "UBL 2.1")
    _sub(raiz, "cbc:CustomizationID", custom_id)
    _sub(raiz, "cbc:ProfileID", profile_id)
    _sub(raiz, "cbc:ProfileExecutionID", documento.emisor.ambiente)
    _sub(raiz, "cbc:ID", documento.numero_completo)
    _sub(
        raiz,
        "cbc:UUID",
        documento.cufe,
        {"schemeID": documento.emisor.ambiente, "schemeName": esquema_uuid},
    )
    _sub(raiz, "cbc:IssueDate", documento.fecha_emision)
    _sub(raiz, "cbc:IssueTime", documento.hora_emision)
    if documento.codigo_tipo in ("01", "20"):
        _sub(raiz, "cbc:DueDate", documento.fecha_vencimiento or documento.fecha_emision)
        _sub(raiz, "cbc:InvoiceTypeCode", documento.codigo_tipo)
    if documento.observaciones:
        _sub(raiz, "cbc:Note", documento.observaciones)
    _sub(raiz, "cbc:DocumentCurrencyCode", documento.moneda)
    _sub(raiz, "cbc:LineCountNumeric", str(len(documento.lineas)))


def _agregar_referencias_nota(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    if not documento.referencia:
        return
    discrepancia = _sub(raiz, "cac:DiscrepancyResponse")
    _sub(discrepancia, "cbc:ReferenceID", documento.referencia.numero_original)
    _sub(discrepancia, "cbc:ResponseCode", documento.referencia.codigo_concepto)
    _sub(discrepancia, "cbc:Description", documento.referencia.motivo)
    referencia_factura = _sub(raiz, "cac:BillingReference")
    doc_ref = _sub(referencia_factura, "cac:InvoiceDocumentReference")
    _sub(doc_ref, "cbc:ID", documento.referencia.numero_original)
    _sub(doc_ref, "cbc:UUID", documento.referencia.cufe_original, {"schemeName": "CUFE-SHA384"})
    _sub(doc_ref, "cbc:IssueDate", documento.referencia.fecha_original)


def _agregar_emisor(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    emisor = documento.emisor
    suplidor = _sub(raiz, "cac:AccountingSupplierParty")
    _sub(suplidor, "cbc:AdditionalAccountID", emisor.tipo_organizacion)
    tercero = _sub(suplidor, "cac:Party")
    nombre_comercial = _sub(tercero, "cac:PartyName")
    _sub(nombre_comercial, "cbc:Name", emisor.nombre_comercial)

    ubicacion = _sub(tercero, "cac:PhysicalLocation")
    _agregar_direccion_emisor(ubicacion, emisor)

    esquema_tributario = _sub(tercero, "cac:PartyTaxScheme")
    _sub(esquema_tributario, "cbc:RegistrationName", emisor.razon_social)
    atributos_nit = {
        "schemeAgencyID": "195",
        "schemeID": emisor.dv,
        "schemeName": emisor.tipo_identificacion,
    }
    _sub(esquema_tributario, "cbc:CompanyID", limpiar_nit(emisor.nit), atributos_nit)
    _sub(esquema_tributario, "cbc:TaxLevelCode", emisor.responsabilidades or "R-99-PN")
    tributo = _sub(esquema_tributario, "cac:TaxScheme")
    _sub(tributo, "cbc:ID", "01")
    _sub(tributo, "cbc:Name", "IVA")

    entidad_legal = _sub(tercero, "cac:PartyLegalEntity")
    _sub(entidad_legal, "cbc:RegistrationName", emisor.razon_social)
    _sub(entidad_legal, "cbc:CompanyID", limpiar_nit(emisor.nit), atributos_nit)
    contacto = _sub(tercero, "cac:Contact")
    _sub(contacto, "cbc:Telephone", emisor.telefono or "0")
    _sub(contacto, "cbc:ElectronicMail", emisor.correo)


def _agregar_adquirente(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    adquirente = documento.adquirente
    cliente = _sub(raiz, "cac:AccountingCustomerParty")
    _sub(cliente, "cbc:AdditionalAccountID", adquirente.tipo_organizacion)
    tercero = _sub(cliente, "cac:Party")
    nombre_comercial = _sub(tercero, "cac:PartyName")
    _sub(nombre_comercial, "cbc:Name", adquirente.nombre)

    atributos_id = {"schemeAgencyID": "195", "schemeName": adquirente.tipo_identificacion}
    if adquirente.dv:
        atributos_id["schemeID"] = adquirente.dv

    esquema_tributario = _sub(tercero, "cac:PartyTaxScheme")
    _sub(esquema_tributario, "cbc:RegistrationName", adquirente.nombre)
    _sub(
        esquema_tributario,
        "cbc:CompanyID",
        limpiar_nit(adquirente.identificacion),
        atributos_id,
    )
    _sub(esquema_tributario, "cbc:TaxLevelCode", adquirente.responsabilidades or "R-99-PN")
    tributo = _sub(esquema_tributario, "cac:TaxScheme")
    _sub(tributo, "cbc:ID", "ZZ")
    _sub(tributo, "cbc:Name", "No aplica")

    entidad_legal = _sub(tercero, "cac:PartyLegalEntity")
    _sub(entidad_legal, "cbc:RegistrationName", adquirente.nombre)
    _sub(entidad_legal, "cbc:CompanyID", limpiar_nit(adquirente.identificacion), atributos_id)
    if adquirente.correo or adquirente.telefono:
        contacto = _sub(tercero, "cac:Contact")
        _sub(contacto, "cbc:Telephone", adquirente.telefono or "0")
        _sub(contacto, "cbc:ElectronicMail", adquirente.correo)


def _agregar_direccion_emisor(padre: ET.Element, emisor: ConfiguracionEmisorDian) -> None:
    direccion = _sub(padre, "cac:Address")
    if emisor.codigo_municipio:
        _sub(direccion, "cbc:ID", emisor.codigo_municipio)
    _sub(direccion, "cbc:CityName", emisor.ciudad or "Bogota")
    _sub(direccion, "cbc:CountrySubentity", emisor.departamento or "Cundinamarca")
    linea_dir = _sub(direccion, "cac:AddressLine")
    _sub(linea_dir, "cbc:Line", emisor.direccion or "Sin direccion")
    pais = _sub(direccion, "cac:Country")
    _sub(pais, "cbc:IdentificationCode", "CO")


def _agregar_medios_pago(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    medio = _sub(raiz, "cac:PaymentMeans")
    _sub(medio, "cbc:ID", documento.forma_pago)
    _sub(medio, "cbc:PaymentMeansCode", documento.medio_pago)
    _sub(
        medio,
        "cbc:PaymentDueDate",
        documento.fecha_vencimiento or documento.fecha_emision,
    )


def _agregar_impuestos_globales(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    agrupado = _agrupar_impuestos(documento.lineas)
    atributos_moneda = {"currencyID": documento.moneda}
    for (codigo, tarifa), datos in agrupado.items():
        total_impuesto = _sub(raiz, "cac:TaxTotal")
        _sub(
            total_impuesto,
            "cbc:TaxAmount",
            formatear_monto_dian(datos["impuesto"]),
            atributos_moneda,
        )
        subtotal_impuesto = _sub(total_impuesto, "cac:TaxSubtotal")
        _sub(
            subtotal_impuesto,
            "cbc:TaxableAmount",
            formatear_monto_dian(datos["base"]),
            atributos_moneda,
        )
        _sub(
            subtotal_impuesto,
            "cbc:TaxAmount",
            formatear_monto_dian(datos["impuesto"]),
            atributos_moneda,
        )
        categoria = _sub(subtotal_impuesto, "cac:TaxCategory")
        _sub(categoria, "cbc:Percent", formatear_monto_dian(tarifa))
        esquema = _sub(categoria, "cac:TaxScheme")
        _sub(esquema, "cbc:ID", codigo)
        _sub(esquema, "cbc:Name", TRIBUTOS_DIAN.get(codigo, "IVA"))


def _agrupar_impuestos(
    lineas: tuple[LineaDocumentoDian, ...],
) -> dict[tuple[str, Decimal], dict[str, Decimal]]:
    grupos: dict[tuple[str, Decimal], dict[str, Decimal]] = {}
    for linea in lineas:
        if linea.impuesto_valor <= Decimal("0.00"):
            continue
        clave = (linea.impuesto_codigo, linea.impuesto_tarifa)
        actual = grupos.setdefault(clave, {"base": Decimal("0.00"), "impuesto": Decimal("0.00")})
        actual["base"] += linea.subtotal
        actual["impuesto"] += linea.impuesto_valor
    return grupos


def _agregar_totales_monetarios(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    etiqueta = "RequestedMonetaryTotal" if documento.codigo_tipo == "92" else "LegalMonetaryTotal"
    total_monetario = _sub(raiz, f"cac:{etiqueta}")
    base_gravable = sum(
        (linea.subtotal for linea in documento.lineas if linea.impuesto_valor > Decimal("0.00")),
        Decimal("0.00"),
    )
    atributos = {"currencyID": documento.moneda}
    _sub(
        total_monetario,
        "cbc:LineExtensionAmount",
        formatear_monto_dian(documento.subtotal),
        atributos,
    )
    _sub(total_monetario, "cbc:TaxExclusiveAmount", formatear_monto_dian(base_gravable), atributos)
    _sub(
        total_monetario, "cbc:TaxInclusiveAmount", formatear_monto_dian(documento.total), atributos
    )
    if documento.descuento_total > Decimal("0.00"):
        _sub(
            total_monetario,
            "cbc:AllowanceTotalAmount",
            formatear_monto_dian(documento.descuento_total),
            atributos,
        )
    _sub(total_monetario, "cbc:PayableAmount", formatear_monto_dian(documento.total), atributos)


def _agregar_lineas(raiz: ET.Element, documento: DocumentoElectronicoDian) -> None:
    mapa = {
        "91": ("CreditNoteLine", "CreditedQuantity"),
        "95": ("CreditNoteLine", "CreditedQuantity"),
        "92": ("DebitNoteLine", "DebitedQuantity"),
    }
    etiqueta_linea, etiqueta_cantidad = mapa.get(
        documento.codigo_tipo,
        ("InvoiceLine", "InvoicedQuantity"),
    )
    for linea in documento.lineas:
        _agregar_una_linea(raiz, documento.moneda, linea, (etiqueta_linea, etiqueta_cantidad))


def _agregar_una_linea(
    raiz: ET.Element,
    moneda: str,
    linea: LineaDocumentoDian,
    etiquetas: tuple[str, str],
) -> None:
    etiqueta_linea, etiqueta_cantidad = etiquetas
    atributos_moneda = {"currencyID": moneda}
    nodo = _sub(raiz, f"cac:{etiqueta_linea}")
    _sub(nodo, "cbc:ID", str(linea.numero_linea))
    _sub(
        nodo,
        f"cbc:{etiqueta_cantidad}",
        formatear_monto_dian(linea.cantidad),
        {"unitCode": linea.unidad_codigo},
    )
    _sub(nodo, "cbc:LineExtensionAmount", formatear_monto_dian(linea.subtotal), atributos_moneda)
    _agregar_impuesto_linea(nodo, moneda, linea)
    articulo = _sub(nodo, "cac:Item")
    _sub(articulo, "cbc:Description", linea.descripcion)
    identificacion_std = _sub(articulo, "cac:StandardItemIdentification")
    _sub(
        identificacion_std,
        "cbc:ID",
        linea.codigo or str(linea.numero_linea),
        {"schemeID": "999"},
    )
    precio = _sub(nodo, "cac:Price")
    _sub(precio, "cbc:PriceAmount", formatear_monto_dian(linea.precio_unitario), atributos_moneda)
    _sub(precio, "cbc:BaseQuantity", "1.00", {"unitCode": linea.unidad_codigo})


def _agregar_impuesto_linea(
    nodo: ET.Element,
    moneda: str,
    linea: LineaDocumentoDian,
) -> None:
    if linea.impuesto_valor <= Decimal("0.00"):
        return
    atributos_moneda = {"currencyID": moneda}
    total_impuesto = _sub(nodo, "cac:TaxTotal")
    _sub(
        total_impuesto,
        "cbc:TaxAmount",
        formatear_monto_dian(linea.impuesto_valor),
        atributos_moneda,
    )
    subtotal_impuesto = _sub(total_impuesto, "cac:TaxSubtotal")
    _sub(
        subtotal_impuesto,
        "cbc:TaxableAmount",
        formatear_monto_dian(linea.subtotal),
        atributos_moneda,
    )
    _sub(
        subtotal_impuesto,
        "cbc:TaxAmount",
        formatear_monto_dian(linea.impuesto_valor),
        atributos_moneda,
    )
    categoria = _sub(subtotal_impuesto, "cac:TaxCategory")
    _sub(categoria, "cbc:Percent", formatear_monto_dian(linea.impuesto_tarifa))
    esquema = _sub(categoria, "cac:TaxScheme")
    _sub(esquema, "cbc:ID", linea.impuesto_codigo)
    _sub(esquema, "cbc:Name", TRIBUTOS_DIAN.get(linea.impuesto_codigo, "IVA"))


def analizar_xml_dian(contenido_xml: bytes | str) -> dict[str, Any]:
    """Extrae y verifica metadatos de XML oficial DIAN (Invoice/Attached/AppResponse).

    Args:
        contenido_xml: Contenido XML en bytes o texto UTF-8.

    Returns:
        Diccionario con tipo de XML, numero, CUFE/CUDE, totales y estado de firma.

    Raises:
        ErrorValidacionDian: Si el contenido XML esta mal formado.
    """
    if isinstance(contenido_xml, str):
        contenido_xml = contenido_xml.encode("utf-8")
    try:
        raiz = ET.fromstring(contenido_xml)
    except ET.ParseError as exc:
        raise ErrorValidacionDian("El archivo XML no es valido.", str(exc)) from exc

    local = _nombre_local(raiz.tag)
    if local == "AttachedDocument":
        return _analizar_attached_document(raiz)
    if local == "ApplicationResponse":
        return _analizar_application_response(raiz)
    return _analizar_documento_tributario(raiz, local)


def _analizar_attached_document(raiz: ET.Element) -> dict[str, Any]:
    resultado = _analizar_documento_tributario(raiz, "AttachedDocument")
    for bloque in _extraer_descripciones_xml(raiz):
        _incorporar_embebido(resultado, bloque)
    embebido = resultado.get("documento_embebido")
    if isinstance(embebido, dict) and not resultado.get("cufe"):
        resultado["cufe"] = embebido.get("cufe", "")
    return resultado


def _incorporar_embebido(resultado: dict[str, Any], bloque: str) -> None:
    subdocumento = _parsear_bloque_seguro(bloque)
    if subdocumento is None:
        return
    tipo_sub = _nombre_local(subdocumento.tag)
    if tipo_sub == "ApplicationResponse":
        resultado["respuesta_dian"] = _analizar_application_response(subdocumento)
    elif tipo_sub in ("Invoice", "CreditNote", "DebitNote"):
        resultado["documento_embebido"] = _analizar_documento_tributario(subdocumento, tipo_sub)


def _extraer_descripciones_xml(raiz: ET.Element) -> list[str]:
    textos: list[str] = []
    for elemento in raiz.iter():
        if _nombre_local(elemento.tag) == "Description" and elemento.text and "<" in elemento.text:
            textos.append(elemento.text.strip())
    return textos


def _parsear_bloque_seguro(texto: str) -> ET.Element | None:
    try:
        return ET.fromstring(texto.encode("utf-8"))
    except ET.ParseError:
        return None


def _analizar_application_response(raiz: ET.Element) -> dict[str, Any]:
    codigo = _buscar_texto(raiz, "ResponseCode")
    descripcion = _buscar_texto(raiz, "Description")
    cufe_referenciado = _buscar_texto(raiz, "UUID")
    return {
        "tipo_xml": "ApplicationResponse",
        "codigo_respuesta": codigo,
        "validado_oficial": codigo == "02",
        "descripcion": descripcion,
        "cufe_referenciado": cufe_referenciado,
        "fecha": _buscar_texto(raiz, "IssueDate"),
    }


def _analizar_documento_tributario(raiz: ET.Element, tipo_xml: str) -> dict[str, Any]:
    cufe = _buscar_texto_directo(raiz, "UUID") or _buscar_texto(raiz, "UUID")
    numero = _buscar_texto_directo(raiz, "ID") or _buscar_texto(raiz, "ID")
    tiene_firma = any(_nombre_local(elemento.tag) == "Signature" for elemento in raiz.iter())
    return {
        "tipo_xml": tipo_xml,
        "numero": numero,
        "cufe": cufe,
        "fecha_emision": _buscar_texto_directo(raiz, "IssueDate"),
        "hora_emision": _buscar_texto_directo(raiz, "IssueTime"),
        "ambiente": _buscar_texto_directo(raiz, "ProfileExecutionID"),
        "tipo_documento_codigo": _buscar_texto_directo(raiz, "InvoiceTypeCode"),
        "total": _buscar_texto(raiz, "PayableAmount"),
        "firmado": tiene_firma,
    }


def _nombre_local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _buscar_texto_directo(raiz: ET.Element, local: str) -> str:
    for hijo in raiz:
        if _nombre_local(hijo.tag) == local and hijo.text:
            return hijo.text.strip()
    return ""


def _buscar_texto(raiz: ET.Element, local: str) -> str:
    for elemento in raiz.iter():
        if _nombre_local(elemento.tag) == local and elemento.text:
            return elemento.text.strip()
    return ""
