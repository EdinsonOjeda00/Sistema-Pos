"""Constructor y prevalidador normativo de documentos electronicos DIAN Colombia.

Recibe payloads comerciales agnosticos (de cualquier POS o ERP) y genera
modelos de dominio validados conforme al Anexo Tecnico FE 1.9 y POS 1.0.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dian_colombia.configuracion import ConfiguracionServicioDian
from dian_colombia.dominio import (
    CODIGOS_TIPO_DOCUMENTO,
    CONCEPTOS_NOTA_CREDITO,
    CONCEPTOS_NOTA_DEBITO,
    CONSUMIDOR_FINAL_DOC,
    CONSUMIDOR_FINAL_NOMBRE,
    ConfiguracionEmisorDian,
    DatosCalculoCufe,
    DatosQrDian,
    DatosTerceroDian,
    DocumentoElectronicoDian,
    LineaDocumentoDian,
    ReferenciaDocumentoDian,
    TipoDocumentoDian,
    calcular_cude,
    calcular_cufe,
    calcular_dv_seguro,
    calcular_software_security_code,
    construir_texto_qr,
    construir_url_qr,
    es_nit_dv_valido,
    fecha_hora_colombia,
    limpiar_nit,
    monto_dian,
    resolver_codigo_identificacion,
    resolver_codigo_unidad,
    resolver_medio_pago,
)
from dian_colombia.errores import ErrorValidacionDian


class EsquemaTerceroOperacion(BaseModel):
    """Esquema Pydantic para validar datos de entrada del adquirente."""

    model_config = ConfigDict(extra="allow")

    nombre: str = CONSUMIDOR_FINAL_NOMBRE
    identificacion: str = ""
    tipo_identificacion: str = "CC"
    dv: str = ""
    responsabilidades: str = "R-99-PN"
    correo: str = ""
    direccion: str = ""
    ciudad: str = ""
    telefono: str = ""


class EsquemaLineaOperacion(BaseModel):
    """Esquema Pydantic para validar cada linea comercial de entrada."""

    model_config = ConfigDict(extra="allow")

    codigo: str | int | None = None
    descripcion: str = ""
    unidad: str = "Unidad"
    cantidad: Decimal | int | float | str = 1
    precio_unitario: Decimal | int | float | str = 0
    subtotal: Decimal | int | float | str | None = None
    impuesto_codigo: str | None = None
    impuesto_tarifa: Decimal | int | float | str = 0
    impuesto_valor: Decimal | int | float | str | None = None


class EsquemaOperacionDian(BaseModel):
    """Esquema Pydantic de la operacion comercial recibida por el constructor."""

    model_config = ConfigDict(extra="allow")

    referencia_externa: str = ""
    tipo_documento: str | None = None
    prefijo: str | None = None
    numero_documento: str | int | None = None
    fecha_expedicion: str | None = None
    hora_expedicion: str | None = None
    fecha_vencimiento: str | None = None
    moneda: str | None = None
    forma_pago: str = "Contado"
    medio_pago: str = "Efectivo"
    observaciones: str = ""
    adquirente: EsquemaTerceroOperacion = Field(default_factory=EsquemaTerceroOperacion)
    lineas: list[EsquemaLineaOperacion] = Field(default_factory=list)


@dataclass(frozen=True)
class _ContextoCodigoUnico:
    """Agrupa los componentes requeridos para calcular CUFE/CUDE y QR."""

    codigo_tipo: str
    numero_completo: str
    fecha_emision: str
    hora_emision: str
    totales: Mapping[str, Decimal]
    emisor: ConfiguracionEmisorDian
    adquirente: DatosTerceroDian
    clave_control: str = ""
    codigo_unico: str = ""


def prevalidar_operacion(
    operacion: Mapping[str, Any],
    configuracion: ConfiguracionServicioDian,
) -> dict[str, Any]:
    """Valida emisor, adquirente, lineas, totales y reglas Anexo 1.9.

    Args:
        operacion: Carga comercial recibida del POS o ERP.
        configuracion: Configuracion vigente del emisor DIAN.

    Returns:
        Diccionario con resultado booleano, lista de errores y advertencias.
    """
    emisor = configuracion.emisor()
    errores: list[str] = []
    advertencias: list[str] = []
    _validar_emisor(emisor, errores, advertencias)
    adquirente = operacion.get("adquirente")
    _validar_adquirente(
        adquirente if isinstance(adquirente, Mapping) else {}, errores, advertencias
    )
    _validar_lineas(operacion, errores)
    _validar_fecha_anexo19(operacion, advertencias)
    return {
        "valido": len(errores) == 0,
        "errores": errores,
        "advertencias": advertencias,
        "referencia_externa": str(operacion.get("referencia_externa") or "").strip(),
        "modalidad": emisor.modalidad,
        "ambiente": emisor.ambiente,
    }


def construir_documento(
    operacion: Mapping[str, Any],
    configuracion: ConfiguracionServicioDian,
    referencia: ReferenciaDocumentoDian | None = None,
) -> DocumentoElectronicoDian:
    """Construye DocumentoElectronicoDian listo para UBL 2.1 desde un payload.

    Args:
        operacion: Payload comercial con adquirente, lineas y forma de pago.
        configuracion: Configuracion del emisor DIAN.
        referencia: Referencia opcional al documento padre para notas.

    Returns:
        Instancia inmutable de DocumentoElectronicoDian lista para serializar.

    Raises:
        ErrorValidacionDian: Si el tipo de documento, payload o lineas son invalidos.
    """
    esquema = _validar_esquema_operacion(operacion)
    emisor = configuracion.emisor()
    tipo_documento, codigo_tipo = _resolver_tipo_documento(operacion, configuracion)
    prefijo, consecutivo = _resolver_numeracion(codigo_tipo, operacion, configuracion)
    fecha_emision, hora_emision = _resolver_fecha_hora(operacion)
    adquirente = _construir_tercero(operacion.get("adquirente"))
    lineas = _construir_lineas(esquema.lineas)
    if not lineas:
        raise ErrorValidacionDian("La operacion debe incluir al menos una linea.")

    totales = _totalizar_lineas(lineas)
    clave_control, pin = _resolver_claves(codigo_tipo, operacion, configuracion)
    numero_completo = f"{prefijo}{consecutivo}"
    contexto_cufe = _ContextoCodigoUnico(
        codigo_tipo=codigo_tipo,
        numero_completo=numero_completo,
        fecha_emision=fecha_emision,
        hora_emision=hora_emision,
        totales=totales,
        emisor=emisor,
        adquirente=adquirente,
        clave_control=clave_control,
    )
    codigo_unico = _calcular_codigo_unico(contexto_cufe)
    contexto_qr = _ContextoCodigoUnico(
        codigo_tipo=codigo_tipo,
        numero_completo=numero_completo,
        fecha_emision=fecha_emision,
        hora_emision=hora_emision,
        totales=totales,
        emisor=emisor,
        adquirente=adquirente,
        codigo_unico=codigo_unico,
    )
    qr_url, qr_texto = _construir_qr(contexto_qr)
    return _ensamblar_documento(
        operacion=operacion,
        configuracion=configuracion,
        contexto=contexto_qr,
        adicional={
            "tipo_documento": tipo_documento,
            "prefijo": prefijo,
            "consecutivo": consecutivo,
            "lineas": lineas,
            "ssc": calcular_software_security_code(emisor.software_id, pin, numero_completo),
            "qr_url": qr_url,
            "qr_texto": qr_texto,
            "referencia": referencia,
        },
    )


def _ensamblar_documento(
    operacion: Mapping[str, Any],
    configuracion: ConfiguracionServicioDian,
    contexto: _ContextoCodigoUnico,
    adicional: Mapping[str, Any],
) -> DocumentoElectronicoDian:
    forma_raw = str(operacion.get("forma_pago") or "Contado").strip().lower()
    forma_pago = "2" if forma_raw in ("2", "credito") else "1"
    totales = contexto.totales
    return DocumentoElectronicoDian(
        tipo_documento=adicional["tipo_documento"],
        codigo_tipo=contexto.codigo_tipo,
        prefijo=adicional["prefijo"],
        numero_consecutivo=adicional["consecutivo"],
        fecha_emision=contexto.fecha_emision,
        hora_emision=contexto.hora_emision,
        fecha_vencimiento=str(operacion.get("fecha_vencimiento") or contexto.fecha_emision)[:10],
        moneda=str(operacion.get("moneda") or configuracion.get("moneda", "COP")),
        forma_pago=forma_pago,
        medio_pago=resolver_medio_pago(str(operacion.get("medio_pago") or "Efectivo")),
        emisor=contexto.emisor,
        adquirente=contexto.adquirente,
        lineas=adicional["lineas"],
        subtotal=totales["subtotal"],
        descuento_total=totales["descuento"],
        valor_iva=totales["iva"],
        valor_inc=totales["inc"],
        valor_ica=totales["ica"],
        total=totales["total"],
        cufe=contexto.codigo_unico,
        software_security_code=adicional["ssc"],
        qr_texto=adicional["qr_texto"],
        qr_url=adicional["qr_url"],
        referencia=adicional["referencia"],
        observaciones=str(operacion.get("observaciones") or "").strip(),
    )


def construir_referencia_nota(
    documento_padre: Mapping[str, Any],
    datos_nota: Mapping[str, Any],
) -> ReferenciaDocumentoDian:
    """Valida concepto tributario y construye referencia al documento original.

    Args:
        documento_padre: Registro del documento electronico original validado.
        datos_nota: Datos de entrada de la nota electronica.

    Returns:
        Instancia inmutable ReferenciaDocumentoDian.

    Raises:
        ErrorValidacionDian: Si el concepto o CUFE del documento original es invalido.
    """
    tipo = str(datos_nota.get("tipo_documento") or TipoDocumentoDian.NOTA_CREDITO.value)
    codigo_tipo = CODIGOS_TIPO_DOCUMENTO.get(tipo, "")
    concepto = str(datos_nota.get("concepto_codigo") or "").strip()
    catalogo = CONCEPTOS_NOTA_DEBITO if codigo_tipo == "92" else CONCEPTOS_NOTA_CREDITO
    if concepto not in catalogo:
        permitidos = ", ".join(catalogo.keys())
        raise ErrorValidacionDian(
            f"Concepto tributario '{concepto}' invalido para {tipo}. "
            f"Codigos permitidos: {permitidos}.",
        )
    cufe_padre = str(documento_padre.get("cufe") or "").strip()
    if not cufe_padre:
        raise ErrorValidacionDian("El documento original no tiene CUFE/CUDE registrado.")
    prefijo_padre = documento_padre["prefijo"]
    numero_padre = documento_padre["numero_documento"]
    motivo = str(datos_nota.get("motivo") or catalogo[concepto]).strip()
    return ReferenciaDocumentoDian(
        numero_original=f"{prefijo_padre}{numero_padre}",
        cufe_original=cufe_padre,
        fecha_original=str(documento_padre.get("fecha_expedicion") or "")[:10],
        codigo_concepto=concepto,
        motivo=motivo,
    )


def _validar_esquema_operacion(operacion: Mapping[str, Any]) -> EsquemaOperacionDian:
    try:
        return EsquemaOperacionDian.model_validate(dict(operacion))
    except ValidationError as exc:
        raise ErrorValidacionDian("Datos de operacion invalidos.", str(exc)) from exc


def _resolver_tipo_documento(
    operacion: Mapping[str, Any],
    configuracion: ConfiguracionServicioDian,
) -> tuple[str, str]:
    tipo_documento = str(
        operacion.get("tipo_documento")
        or configuracion.get("tipo_defecto", TipoDocumentoDian.FACTURA_ELECTRONICA.value)
    )
    codigo_tipo = CODIGOS_TIPO_DOCUMENTO.get(tipo_documento)
    if not codigo_tipo:
        raise ErrorValidacionDian(f"Tipo de documento DIAN invalido: {tipo_documento}")
    return tipo_documento, codigo_tipo


def _construir_qr(contexto: _ContextoCodigoUnico) -> tuple[str, str]:
    totales = contexto.totales
    qr_url = construir_url_qr(contexto.codigo_unico, contexto.emisor.ambiente)
    qr_texto = construir_texto_qr(
        DatosQrDian(
            numero_documento=contexto.numero_completo,
            fecha_emision=contexto.fecha_emision,
            hora_emision=contexto.hora_emision,
            nit_emisor=contexto.emisor.nit,
            identificacion_adquirente=contexto.adquirente.identificacion,
            valor_bruto=totales["subtotal"],
            valor_iva=totales["iva"],
            valor_otros_impuestos=totales["inc"] + totales["ica"],
            valor_total=totales["total"],
            codigo_unico=contexto.codigo_unico,
            tipo_ambiente=contexto.emisor.ambiente,
            es_cude=contexto.codigo_tipo != "01",
        ),
    )
    return qr_url, qr_texto


def _validar_emisor(
    emisor: ConfiguracionEmisorDian,
    errores: list[str],
    advertencias: list[str],
) -> None:
    if not emisor.razon_social:
        errores.append("Falta razon_social del emisor en la configuracion DIAN.")
    nit_limpio = limpiar_nit(emisor.nit)
    if not nit_limpio:
        errores.append("Falta NIT del emisor en la configuracion DIAN.")
    elif not es_nit_dv_valido(nit_limpio, emisor.dv):
        errores.append(f"El DV '{emisor.dv}' no corresponde al NIT {nit_limpio}.")
    if not emisor.correo:
        errores.append("Falta correo electronico del emisor.")
    if emisor.rango_desde > emisor.rango_hasta:
        errores.append("Rango autorizado DIAN invalido (rango_desde > rango_hasta).")
    if not emisor.resolucion:
        advertencias.append("No se ha configurado numero de resolucion DIAN.")
    if emisor.modalidad == "software_propio" and not emisor.software_id:
        errores.append("Modalidad software_propio exige software_id configurado.")


def _validar_adquirente(
    adquirente: Mapping[str, Any],
    errores: list[str],
    advertencias: list[str],
) -> None:
    nombre = str(adquirente.get("nombre") or "").strip()
    if not nombre:
        errores.append("Falta nombre o razon social del adquirente.")
        return
    if nombre.lower() == CONSUMIDOR_FINAL_NOMBRE.lower():
        return
    if not limpiar_nit(str(adquirente.get("identificacion") or "")):
        errores.append("Falta numero de identificacion / NIT del adquirente.")
    if not str(adquirente.get("correo") or "").strip():
        advertencias.append("Adquirente sin correo para envio de representacion grafica.")


def _validar_lineas(operacion: Mapping[str, Any], errores: list[str]) -> None:
    lineas_raw = operacion.get("lineas")
    if not isinstance(lineas_raw, Sequence) or isinstance(lineas_raw, str) or not lineas_raw:
        errores.append("La operacion no incluye lineas de detalle.")
        return
    total = sum((_total_linea_crudo(linea) for linea in lineas_raw), Decimal("0.00"))
    if total <= Decimal("0.00"):
        errores.append("El total de la operacion debe ser mayor que cero.")


def _total_linea_crudo(linea: Mapping[str, Any]) -> Decimal:
    cantidad = monto_dian(linea.get("cantidad", 1))
    precio = monto_dian(linea.get("precio_unitario", 0))
    subtotal = monto_dian(linea.get("subtotal", cantidad * precio))
    impuesto = monto_dian(linea.get("impuesto_valor", 0))
    return subtotal + impuesto


def _validar_fecha_anexo19(operacion: Mapping[str, Any], advertencias: list[str]) -> None:
    hoy_colombia, _ = fecha_hora_colombia()
    fecha_operacion = str(operacion.get("fecha_expedicion") or "")[:10]
    if fecha_operacion and fecha_operacion != hoy_colombia:
        advertencias.append(
            f"Anexo Tecnico 1.9: la fecha indicada ({fecha_operacion}) difiere de la "
            f"fecha actual Colombia ({hoy_colombia}).",
        )


def _construir_tercero(adquirente_raw: object) -> DatosTerceroDian:
    adquirente = adquirente_raw if isinstance(adquirente_raw, Mapping) else {}
    nombre = str(adquirente.get("nombre") or CONSUMIDOR_FINAL_NOMBRE).strip()
    if nombre.lower() == CONSUMIDOR_FINAL_NOMBRE.lower():
        return DatosTerceroDian(
            nombre=CONSUMIDOR_FINAL_NOMBRE,
            identificacion=CONSUMIDOR_FINAL_DOC,
            tipo_identificacion="13",
            tipo_organizacion="2",
            correo=str(adquirente.get("correo") or "").strip(),
        )
    numero_doc = limpiar_nit(str(adquirente.get("identificacion") or "")) or CONSUMIDOR_FINAL_DOC
    tipo_id = resolver_codigo_identificacion(str(adquirente.get("tipo_identificacion") or "CC"))
    dv = str(adquirente.get("dv") or "").strip()
    if tipo_id == "31" and not dv:
        dv = calcular_dv_seguro(numero_doc)
    return DatosTerceroDian(
        nombre=nombre,
        identificacion=numero_doc,
        tipo_identificacion=tipo_id,
        dv=dv,
        tipo_organizacion="1" if tipo_id == "31" else "2",
        responsabilidades=str(adquirente.get("responsabilidades") or "R-99-PN").strip(),
        correo=str(adquirente.get("correo") or "").strip(),
        direccion=str(adquirente.get("direccion") or "").strip(),
        ciudad=str(adquirente.get("ciudad") or "").strip(),
        telefono=str(adquirente.get("telefono") or "").strip(),
    )


def _construir_lineas(detalle: Sequence[EsquemaLineaOperacion]) -> tuple[LineaDocumentoDian, ...]:
    resultado: list[LineaDocumentoDian] = []
    for indice, item in enumerate(detalle, start=1):
        cantidad = monto_dian(item.cantidad)
        precio = monto_dian(item.precio_unitario)
        bruto = monto_dian(cantidad * precio)
        subtotal = monto_dian(item.subtotal if item.subtotal is not None else bruto)
        tarifa = monto_dian(item.impuesto_tarifa)
        impuesto_valor = monto_dian(
            item.impuesto_valor
            if item.impuesto_valor is not None
            else (subtotal * tarifa / Decimal("100"))
        )
        descuento = max(Decimal("0.00"), monto_dian(bruto - subtotal))
        impuesto_codigo = str(
            item.impuesto_codigo or ("01" if impuesto_valor > Decimal("0.00") else "ZZ")
        )
        resultado.append(
            LineaDocumentoDian(
                numero_linea=indice,
                codigo=str(item.codigo if item.codigo is not None else indice),
                descripcion=item.descripcion.strip() or f"Item {indice}",
                unidad_codigo=resolver_codigo_unidad(item.unidad or "Unidad"),
                cantidad=cantidad,
                precio_unitario=precio,
                descuento_valor=descuento,
                subtotal=subtotal,
                impuesto_codigo=impuesto_codigo,
                impuesto_tarifa=tarifa,
                impuesto_valor=impuesto_valor,
                total_linea=monto_dian(subtotal + impuesto_valor),
            ),
        )
    return tuple(resultado)


def _totalizar_lineas(lineas: tuple[LineaDocumentoDian, ...]) -> dict[str, Decimal]:
    subtotal = sum((linea.subtotal for linea in lineas), Decimal("0.00"))
    descuento = sum((linea.descuento_valor for linea in lineas), Decimal("0.00"))
    iva = sum(
        (linea.impuesto_valor for linea in lineas if linea.impuesto_codigo == "01"),
        Decimal("0.00"),
    )
    inc = sum(
        (linea.impuesto_valor for linea in lineas if linea.impuesto_codigo == "04"),
        Decimal("0.00"),
    )
    ica = sum(
        (linea.impuesto_valor for linea in lineas if linea.impuesto_codigo == "03"),
        Decimal("0.00"),
    )
    otros = sum(
        (
            linea.impuesto_valor
            for linea in lineas
            if linea.impuesto_codigo not in ("01", "03", "04")
        ),
        Decimal("0.00"),
    )
    return {
        "subtotal": monto_dian(subtotal),
        "descuento": monto_dian(descuento),
        "iva": monto_dian(iva),
        "inc": monto_dian(inc),
        "ica": monto_dian(ica),
        "total": monto_dian(subtotal + iva + inc + ica + otros),
    }


def _resolver_numeracion(
    codigo_tipo: str,
    operacion: Mapping[str, Any],
    configuracion: ConfiguracionServicioDian,
) -> tuple[str, str]:
    claves = {
        "01": ("prefijo_fe", "siguiente_fe", "FE"),
        "20": ("prefijo_pos", "siguiente_pos", "POS"),
        "91": ("prefijo_nc", "siguiente_nc", "NC"),
        "92": ("prefijo_nd", "siguiente_nd", "ND"),
        "95": ("prefijo_nc", "siguiente_nc", "NC"),
    }
    clave_prefijo, clave_siguiente, prefijo_defecto = claves.get(codigo_tipo, claves["01"])
    prefijo = str(operacion.get("prefijo") or configuracion.get(clave_prefijo, prefijo_defecto))
    numero = str(
        operacion.get("numero_documento") or configuracion.entero(clave_siguiente, 1)
    ).strip()
    return prefijo.strip(), numero


def _resolver_fecha_hora(operacion: Mapping[str, Any]) -> tuple[str, str]:
    fecha_hoy, hora_hoy = fecha_hora_colombia()
    fecha = str(operacion.get("fecha_expedicion") or fecha_hoy)[:10]
    hora = str(operacion.get("hora_expedicion") or hora_hoy).strip()
    return fecha, hora


def _resolver_claves(
    codigo_tipo: str,
    operacion: Mapping[str, Any],
    configuracion: ConfiguracionServicioDian,
) -> tuple[str, str]:
    clave_tecnica = str(
        operacion.get("clave_tecnica")
        or configuracion.leer_secreto("clave_tecnica_env", "DIAN_CLAVE_TECNICA")
    ).strip()
    pin = str(
        operacion.get("software_pin")
        or configuracion.leer_secreto("software_pin_env", "DIAN_SOFTWARE_PIN")
    ).strip()
    # Factura (01) usa Clave Tecnica; NC/ND/POS Equivalente usan PIN del software.
    clave_control = clave_tecnica if codigo_tipo == "01" else pin
    return clave_control, pin


def _calcular_codigo_unico(contexto: _ContextoCodigoUnico) -> str:
    totales = contexto.totales
    datos = DatosCalculoCufe(
        numero_documento=contexto.numero_completo,
        fecha_emision=contexto.fecha_emision,
        hora_emision=contexto.hora_emision,
        valor_bruto=totales["subtotal"],
        valor_iva=totales["iva"],
        valor_inc=totales["inc"],
        valor_ica=totales["ica"],
        valor_total=totales["total"],
        nit_emisor=contexto.emisor.nit,
        identificacion_adquirente=contexto.adquirente.identificacion,
        clave_control=contexto.clave_control,
        tipo_ambiente=contexto.emisor.ambiente,
    )
    return calcular_cufe(datos) if contexto.codigo_tipo == "01" else calcular_cude(datos)
