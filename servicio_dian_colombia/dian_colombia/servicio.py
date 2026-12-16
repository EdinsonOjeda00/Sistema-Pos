"""Servicio autonomo de Facturacion Electronica DIAN Colombia.

Orquesta todas las operaciones tributarias de manera completamente independiente
de cualquier sistema comercial (POS/ERP), apoyado en su propia base SQLite,
configuracion JSON sin secretos y adaptadores de transmision oficiales.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from dian_colombia.almacenamiento import RepositorioDianSqlite
from dian_colombia.configuracion import ConfiguracionServicioDian
from dian_colombia.constructor import (
    construir_documento,
    construir_referencia_nota,
    prevalidar_operacion,
)
from dian_colombia.dominio import (
    AMBIENTES_DIAN,
    ESTADOS_DIAN,
    MODALIDADES_DIAN,
    TIPOS_DOCUMENTO_DIAN,
    TIPOS_NOTA_DIAN,
    ConfiguracionEmisorDian,
    DocumentoElectronicoDian,
    PuertoFirmadorDian,
    PuertoTransmisionDian,
    RespuestaTransmisionDian,
    ahora_colombia,
    construir_nombre_archivo_dian,
)
from dian_colombia.errores import (
    ErrorDuplicadoDian,
    ErrorEstadoDian,
    ErrorNoEncontradoDian,
    ErrorValidacionDian,
)
from dian_colombia.firma_xades import EmpaquetadorZipDian, FirmadorXadesEpes
from dian_colombia.telemetria import ContextoTraza, obtener_logger, redactar_estructura
from dian_colombia.transporte import (
    AdaptadorServicioGratuito,
    ClienteProveedorTecnologico,
    ClienteSoapDian,
)
from dian_colombia.ubl_xml import analizar_xml_dian, generar_xml_ubl

LOG = obtener_logger(__name__)


@dataclass(frozen=True)
class _ContextoPersistenciaEnvio:
    """Agrupa datos necesarios para persistir la respuesta de transmision DIAN."""

    referencia: str
    operacion: Mapping[str, Any]
    generado: Mapping[str, Any]
    respuesta: RespuestaTransmisionDian
    emisor: ConfiguracionEmisorDian
    usuario: str


@dataclass(frozen=True)
class _ContextoRegistroNota:
    """Agrupa metadatos de construccion del registro SQLite de una nota DIAN."""

    documento_padre: Mapping[str, Any]
    documento_nota: DocumentoElectronicoDian
    ruta_xml: str
    estado_nota: str
    datos_nota: Mapping[str, Any]
    usuario: str


class ServicioFacturacionDian:
    """Fachada principal del complemento/servicio DIAN Colombia.

    Attributes:
        carpeta_datos: Directorio autonomo para SQLite, configuracion y XMLs.
        config: Instancia de configuracion no sensible del emisor.
        repo: Repositorio SQLite autonomo de documentos, notas y eventos.
        firmador: Puerto de firma digital XAdES-EPES.
    """

    def __init__(
        self,
        carpeta_datos: str,
        configuracion: ConfiguracionServicioDian | None = None,
        firmador: PuertoFirmadorDian | None = None,
        transmisor: PuertoTransmisionDian | None = None,
    ) -> None:
        """Inicializa el servicio DIAN con su carpeta de datos y puertos.

        Args:
            carpeta_datos: Ruta al directorio autonomo de almacenamiento DIAN.
            configuracion: Configuracion inyectada opcional.
            firmador: Implementacion opcional de ``PuertoFirmadorDian``.
            transmisor: Implementacion opcional de ``PuertoTransmisionDian``.
        """
        self.carpeta_datos = os.path.abspath(carpeta_datos)
        os.makedirs(self.carpeta_datos, exist_ok=True)
        self.config = configuracion or ConfiguracionServicioDian(
            os.path.join(self.carpeta_datos, "dian_config.json"),
        )
        self.repo = RepositorioDianSqlite(
            os.path.join(self.carpeta_datos, "dian_colombia.db"),
        )
        self.firmador: PuertoFirmadorDian = firmador or FirmadorXadesEpes()
        self._transmisor_inyectado = transmisor

    def __enter__(self) -> Self:
        """Habilita el uso del servicio en un bloque ``with``."""
        return self

    def __exit__(self, _tipo: object, _valor: object, _traza: object) -> None:
        """Cierra recursos SQLite al salir del bloque ``with``."""
        self.cerrar()

    def cerrar(self) -> None:
        """Libera la conexion SQLite subyacente del repositorio."""
        self.repo.cerrar()

    def estado_servicio(self) -> dict[str, Any]:
        """Retorna estado operativo, modalidad y presencia de secretos en entorno.

        Returns:
            Diccionario de salud del servicio sin exponer valores secretos.
        """
        emisor = self.config.emisor()
        ambiente_info = AMBIENTES_DIAN.get(emisor.ambiente, AMBIENTES_DIAN["2"])
        cert_ok = bool(emisor.certificado_ruta and os.path.exists(emisor.certificado_ruta))
        return {
            "modalidad": emisor.modalidad,
            "modalidad_descripcion": MODALIDADES_DIAN.get(emisor.modalidad, emisor.modalidad),
            "ambiente": emisor.ambiente,
            "ambiente_nombre": ambiente_info["nombre"],
            "endpoint_soap": ambiente_info["endpoint"],
            "prefijo_fe": emisor.prefijo,
            "resolucion": emisor.resolucion,
            "rango_autorizado": [emisor.rango_desde, emisor.rango_hasta],
            "software_id_configurado": bool(emisor.software_id),
            "test_set_id_configurado": bool(emisor.test_set_id),
            "certificado_presente": cert_ok,
            "clave_tecnica_en_entorno": bool(
                self.config.leer_secreto("clave_tecnica_env", "DIAN_CLAVE_TECNICA"),
            ),
            "software_pin_en_entorno": bool(
                self.config.leer_secreto("software_pin_env", "DIAN_SOFTWARE_PIN"),
            ),
            "cert_password_en_entorno": bool(
                self.config.leer_secreto("cert_password_env", "DIAN_CERT_PASSWORD"),
            ),
            "resumen": self.repo.resumen(),
        }

    def obtener_configuracion(self) -> dict[str, Any]:
        """Devuelve la configuracion no sensible vigente del emisor.

        Returns:
            Copia del diccionario de configuracion.
        """
        return dict(self.config.datos)

    def actualizar_configuracion(self, cambios: Mapping[str, Any]) -> dict[str, Any]:
        """Valida y persiste cambios de configuracion no sensible.

        Args:
            cambios: Parametros tributarios a actualizar.

        Returns:
            Configuracion resultante tras persistir.

        Raises:
            ErrorValidacionDian: Si modalidad o ambiente no son reconocidos.
        """
        modalidad = cambios.get("modalidad")
        if modalidad is not None and modalidad not in MODALIDADES_DIAN:
            raise ErrorValidacionDian(f"Modalidad DIAN invalida: {modalidad}")
        ambiente = cambios.get("ambiente")
        if ambiente is not None and str(ambiente) not in AMBIENTES_DIAN:
            raise ErrorValidacionDian(f"Ambiente DIAN invalido: {ambiente}")
        return self.config.actualizar(cambios, persistir=True)

    def resumen(self) -> dict[str, int]:
        """Devuelve contadores consolidados de documentos y notas.

        Returns:
            Diccionario con conteos por estado DIAN.
        """
        return self.repo.resumen()

    def listar_documentos(
        self,
        filtro: str = "",
        estado: str = "Todos",
        limite: int = 400,
    ) -> list[dict[str, Any]]:
        """Lista documentos electronicos almacenados en SQLite.

        Args:
            filtro: Filtro de texto libre.
            estado: Filtro por estado de validacion o ``"Todos"``.
            limite: Limite maximo de filas.

        Returns:
            Lista de registros de documentos electronicos.
        """
        return self.repo.listar_documentos(filtro=filtro, estado=estado, limite=limite)

    def obtener_documento(self, referencia_externa: str) -> dict[str, Any]:
        """Consulta un documento electronico por su referencia externa.

        Args:
            referencia_externa: Referencia comercial unica del documento.

        Returns:
            Registro completo del documento con sus eventos y notas.

        Raises:
            ErrorNoEncontradoDian: Si no existe documento para esa referencia.
        """
        documento = self.repo.obtener_documento(referencia_externa)
        if not documento:
            raise ErrorNoEncontradoDian(
                f"No existe documento electronico para la referencia '{referencia_externa}'.",
            )
        return documento

    def listar_notas(
        self,
        referencia_externa: str | None = None,
        limite: int = 200,
    ) -> list[dict[str, Any]]:
        """Lista notas electronicas emitidas.

        Args:
            referencia_externa: Referencia del documento padre opcional.
            limite: Maximo de registros retornados.

        Returns:
            Lista de diccionarios de notas electronicas.
        """
        return self.repo.listar_notas(referencia_externa=referencia_externa, limite=limite)

    def prevalidar(self, operacion: Mapping[str, Any]) -> dict[str, Any]:
        """Prevalida la operacion contra reglas del Anexo Tecnico DIAN 1.9.

        Args:
            operacion: Payload comercial a validar.

        Returns:
            Resultado con bandera ``valido``, errores y advertencias.
        """
        return prevalidar_operacion(operacion, self.config)

    def verificar_xml_oficial(self, origen: str | bytes) -> dict[str, Any]:
        """Analiza y extrae metadatos de un XML oficial DIAN.

        Args:
            origen: Contenido XML directo o ruta a archivo XML local.

        Returns:
            Diccionario con metadatos tributarios y estado de aprobacion.
        """
        contenido = self._leer_xml(origen)
        return analizar_xml_dian(contenido)

    def generar_xml(self, operacion: Mapping[str, Any]) -> dict[str, Any]:
        """Genera XML UBL 2.1, CUFE/CUDE, QR y guarda el archivo generado.

        Args:
            operacion: Datos comerciales de la factura o documento equivalente.

        Returns:
            Diccionario con totales, CUFE/CUDE, QR, ruta y XML en UTF-8.
        """
        documento = construir_documento(operacion, self.config)
        xml_bytes = generar_xml_ubl(documento)
        consecutivo = (
            int(documento.numero_consecutivo) if documento.numero_consecutivo.isdigit() else 1
        )
        nombre_xml, nombre_zip = construir_nombre_archivo_dian(
            documento.codigo_tipo,
            documento.emisor.nit,
            consecutivo,
        )
        ruta_xml = self._guardar_archivo("xml", nombre_xml, xml_bytes)
        return _resultado_xml_como_dict(
            operacion=operacion,
            documento=documento,
            nombres=(nombre_xml, nombre_zip, ruta_xml),
            xml_bytes=xml_bytes,
        )

    def registrar_asistido(
        self,
        datos: Mapping[str, Any],
        usuario: str = "api_dian",
        contexto: ContextoTraza | None = None,
    ) -> dict[str, Any]:
        """Registra o actualiza trazabilidad de un documento emitido en Servicio Gratuito.

        Args:
            datos: Datos de emision, evidencia CUFE/XML y estado DIAN.
            usuario: Usuario responsable de la operacion.
            contexto: Contexto de traza opcional para observabilidad.

        Returns:
            Documento registrado con eventos y notas actualizados.
        """
        traza = contexto or ContextoTraza.nuevo("registrar_asistido")
        referencia = _exigir_referencia(datos)
        existente = self.repo.obtener_documento(referencia)
        registro = self._construir_registro_asistido(referencia, existente, datos, usuario)
        self._verificar_unicidad(referencia, registro)
        detalle = _formatear_detalle_evento(registro)
        self.repo.guardar_documento(registro, detalle)
        self._avanzar_consecutivo(
            str(registro["tipo_documento"]),
            str(registro["prefijo"]),
            str(registro["numero_documento"]),
        )
        LOG.info(
            "documento_dian_registrado",
            referencia=referencia,
            estado=registro["estado_validacion"],
            trace_id=traza.trace_id,
        )
        return self.obtener_documento(referencia)

    def transmitir(
        self,
        operacion: Mapping[str, Any],
        usuario: str = "api_dian",
        contexto: ContextoTraza | None = None,
    ) -> dict[str, Any]:
        """Orquesta envio oficial en ``software_propio`` o ``proveedor_tecnologico``.

        Args:
            operacion: Payload comercial completo del documento a transmitir.
            usuario: Usuario ejecutor.
            contexto: Contexto de traza opcional para logs estructurados.

        Returns:
            Diccionario con ``documento`` persistido y ``respuesta_dian``.

        Raises:
            ErrorValidacionDian: Si falla la prevalidacion tecnica.
        """
        traza = contexto or ContextoTraza.nuevo("transmitir")
        referencia = _exigir_referencia(operacion)
        emisor = self.config.emisor()
        transmisor = self._resolver_transmisor(emisor)
        if emisor.modalidad == "servicio_gratuito" and self._transmisor_inyectado is None:
            transmisor.transmitir("", "", operacion)

        self._exigir_prevalidacion(operacion)
        generado, zip_b64 = self._preparar_paquete_envio(operacion, emisor)
        opciones_envio = {
            "test_set_id": operacion.get("test_set_id") or emisor.test_set_id,
            "asincrono": bool(operacion.get("asincrono", False)),
            "tipo_documento": generado["tipo_documento"],
        }
        respuesta = transmisor.transmitir(str(generado["nombre_zip"]), zip_b64, opciones_envio)
        LOG.info(
            "documento_dian_transmitido",
            referencia=referencia,
            codigo_estado=respuesta.codigo_estado,
            es_valido=respuesta.es_valido,
            trace_id=traza.trace_id,
        )
        documento = self._persistir_respuesta_envio(
            _ContextoPersistenciaEnvio(
                referencia=referencia,
                operacion=operacion,
                generado=generado,
                respuesta=respuesta,
                emisor=emisor,
                usuario=usuario,
            ),
            traza,
        )
        return {"documento": documento, "respuesta_dian": respuesta.__dict__}

    def consultar_estado(
        self,
        referencia_externa: str,
        usuario: str = "api_dian",
        es_zip: bool = False,
        contexto: ContextoTraza | None = None,
    ) -> dict[str, Any]:
        """Consulta el estado oficial en DIAN (``GetStatus`` / ``GetStatusZip``).

        Args:
            referencia_externa: Referencia comercial del documento consultado.
            usuario: Usuario que solicita la consulta.
            es_zip: True si debe consultar por ZipKey mediante ``GetStatusZip``.
            contexto: Contexto de traza opcional.

        Returns:
            Diccionario con ``documento`` actualizado y ``respuesta_dian``.

        Raises:
            ErrorValidacionDian: Si el documento carece de CUFE/CUDE y ZipKey.
        """
        traza = contexto or ContextoTraza.nuevo("consultar_estado")
        documento = self.obtener_documento(referencia_externa)
        track = documento["track_id"] if es_zip else (documento["cufe"] or documento["track_id"])
        if not track:
            raise ErrorValidacionDian("El documento no posee CUFE/CUDE ni ZipKey.")

        transmisor = self._resolver_transmisor(self.config.emisor())
        respuesta = transmisor.consultar_estado(str(track), es_zip=es_zip)
        nuevo_estado = _mapear_estado(respuesta)
        mensaje = respuesta.mensaje_estado or respuesta.descripcion_estado
        cambios = {
            "estado_validacion": nuevo_estado,
            "fecha_validacion": respuesta.fecha_validacion or documento["fecha_validacion"],
            "codigo_respuesta": respuesta.codigo_estado,
            "mensaje_respuesta": mensaje,
            "actualizado": ahora_colombia(),
            "usuario": usuario,
        }
        self.repo.actualizar_estado_consulta(
            int(documento["id"]),
            cambios,
            f"Consulta DIAN [{respuesta.codigo_estado}]: {mensaje}",
        )
        LOG.info(
            "estado_dian_consultado",
            referencia=referencia_externa,
            estado=nuevo_estado,
            trace_id=traza.trace_id,
        )
        return {
            "documento": self.obtener_documento(referencia_externa),
            "respuesta_dian": respuesta.__dict__,
        }

    def emitir_nota(
        self,
        referencia_externa: str,
        datos_nota: Mapping[str, Any],
        usuario: str = "api_dian",
        contexto: ContextoTraza | None = None,
    ) -> dict[str, Any]:
        """Emite Nota Credito (91), Nota Debito (92) o Nota Ajuste POS (95).

        Args:
            referencia_externa: Referencia del documento original validado.
            datos_nota: Datos de concepto, motivo, lineas y numeracion de la nota.
            usuario: Usuario emisor de la nota.
            contexto: Contexto de traza opcional.

        Returns:
            Registro almacenado de la nota incluyendo su contenido ``xml``.

        Raises:
            ErrorEstadoDian: Si el documento padre no esta en estado ``Validado``.
            ErrorValidacionDian: Si el tipo o concepto de nota es invalido.
        """
        traza = contexto or ContextoTraza.nuevo("emitir_nota")
        doc_padre = self.obtener_documento(referencia_externa)
        if doc_padre["estado_validacion"] != "Validado":
            raise ErrorEstadoDian(
                "Solo se pueden emitir notas sobre documentos en estado 'Validado'.",
            )
        tipo_nota = str(datos_nota.get("tipo_documento") or "Nota Credito Electronica")
        if tipo_nota not in TIPOS_NOTA_DIAN:
            raise ErrorValidacionDian(f"Tipo de nota invalido: {tipo_nota}")
        estado_nota = _validar_estado_nota(datos_nota)
        return self._persistir_nota_construida(
            doc_padre=doc_padre,
            datos_nota={**datos_nota, "tipo_documento": tipo_nota},
            estado_nota=estado_nota,
            usuario_y_traza=(usuario, traza),
        )

    def _persistir_nota_construida(
        self,
        doc_padre: Mapping[str, Any],
        datos_nota: Mapping[str, Any],
        estado_nota: str,
        usuario_y_traza: tuple[str, ContextoTraza],
    ) -> dict[str, Any]:
        usuario, traza = usuario_y_traza
        tipo_nota = str(datos_nota["tipo_documento"])
        operacion_nota = self._armar_operacion_nota(doc_padre, datos_nota, tipo_nota)
        referencia = construir_referencia_nota(doc_padre, datos_nota)
        doc_nota = construir_documento(operacion_nota, self.config, referencia=referencia)
        xml_bytes = generar_xml_ubl(doc_nota)
        consecutivo = (
            int(doc_nota.numero_consecutivo) if doc_nota.numero_consecutivo.isdigit() else 1
        )
        nombre_xml, _ = construir_nombre_archivo_dian(
            doc_nota.codigo_tipo,
            doc_nota.emisor.nit,
            consecutivo,
        )
        ruta_xml = self._guardar_archivo("notas", nombre_xml, xml_bytes)
        registro_nota = _construir_registro_nota(
            _ContextoRegistroNota(
                documento_padre=doc_padre,
                documento_nota=doc_nota,
                ruta_xml=ruta_xml,
                estado_nota=estado_nota,
                datos_nota=datos_nota,
                usuario=usuario,
            ),
        )
        detalle = (
            f"{doc_nota.tipo_documento} {doc_nota.prefijo}-{doc_nota.numero_consecutivo} "
            f"(Concepto {referencia.codigo_concepto}): {referencia.motivo}"
        )
        nota_id = self.repo.guardar_nota(registro_nota, detalle)
        self._avanzar_consecutivo(
            doc_nota.tipo_documento,
            doc_nota.prefijo,
            doc_nota.numero_consecutivo,
        )
        nota = self.repo.uno("SELECT * FROM dian_notes WHERE id=?", (nota_id,))
        if nota is None:
            raise ErrorNoEncontradoDian(f"No se pudo recuperar la nota creada ({nota_id}).")
        nota["xml"] = xml_bytes.decode("utf-8")
        LOG.info("nota_dian_emitida", nota_id=nota_id, tipo=tipo_nota, trace_id=traza.trace_id)
        return nota

    def _exigir_prevalidacion(self, operacion: Mapping[str, Any]) -> None:
        prevalidacion = self.prevalidar(operacion)
        if not prevalidacion["valido"]:
            errores = "; ".join(prevalidacion["errores"])
            raise ErrorValidacionDian(f"Prevalidacion DIAN fallida: {errores}")

    def _preparar_paquete_envio(
        self,
        operacion: Mapping[str, Any],
        emisor: ConfiguracionEmisorDian,
    ) -> tuple[dict[str, Any], str]:
        generado = self.generar_xml(operacion)
        xml_bytes = str(generado["xml"]).encode("utf-8")
        if emisor.modalidad == "software_propio":
            xml_bytes = self._firmar_xml(xml_bytes, emisor, operacion)
            generado["ruta_xml"] = self._guardar_archivo(
                "xml_firmado",
                str(generado["nombre_xml"]),
                xml_bytes,
            )
        zip_bytes, zip_b64 = EmpaquetadorZipDian.empaquetar(
            xml_bytes,
            str(generado["nombre_xml"]),
        )
        self._guardar_archivo("zip", str(generado["nombre_zip"]), zip_bytes)
        return generado, zip_b64

    def _resolver_transmisor(self, emisor: ConfiguracionEmisorDian) -> PuertoTransmisionDian:
        if self._transmisor_inyectado is not None:
            return self._transmisor_inyectado
        if emisor.modalidad == "software_propio":
            return ClienteSoapDian(ambiente=emisor.ambiente)
        if emisor.modalidad == "proveedor_tecnologico":
            token = self.config.leer_secreto("pt_token_env", "DIAN_PT_TOKEN")
            return ClienteProveedorTecnologico(str(self.config.get("pt_url") or ""), token)
        return AdaptadorServicioGratuito()

    def _firmar_xml(
        self,
        xml_bytes: bytes,
        emisor: ConfiguracionEmisorDian,
        operacion: Mapping[str, Any],
    ) -> bytes:
        ruta_cert = str(operacion.get("certificado_ruta") or emisor.certificado_ruta).strip()
        clave = str(
            operacion.get("cert_password")
            or self.config.leer_secreto("cert_password_env", "DIAN_CERT_PASSWORD")
        ).strip()
        return self.firmador.firmar_xml(xml_bytes, ruta_cert, clave)

    def _guardar_archivo(self, subcarpeta: str, nombre: str, contenido: bytes) -> str:
        carpeta = os.path.join(self.carpeta_datos, subcarpeta)
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, nombre)
        with open(ruta, "wb") as archivo:
            archivo.write(contenido)
        return ruta

    @staticmethod
    def _leer_xml(origen: str | bytes) -> bytes:
        if isinstance(origen, bytes):
            return origen
        texto = (origen or "").strip()
        if not texto:
            raise ErrorValidacionDian("Debe proporcionar contenido XML o ruta de archivo XML.")
        if "<" in texto:
            return texto.encode("utf-8")
        if not os.path.exists(texto):
            raise ErrorValidacionDian("La ruta del archivo XML indicada no existe.")
        with open(texto, "rb") as archivo:
            return archivo.read()

    def _construir_registro_asistido(
        self,
        referencia: str,
        existente: Mapping[str, Any] | None,
        datos: Mapping[str, Any],
        usuario: str,
    ) -> dict[str, Any]:
        tipo, estado, prefijo, numero = self._validar_cabecera_asistida(
            referencia,
            existente,
            datos,
        )
        ruta_pdf = str(datos.get("ruta_pdf") or "").strip()
        ruta_xml = str(datos.get("ruta_xml") or "").strip()
        _verificar_rutas(ruta_pdf, ruta_xml)
        cufe = self._verificar_evidencia(str(datos.get("cufe") or "").strip(), ruta_xml, estado)
        marca = ahora_colombia()
        adquirente_raw = datos.get("adquirente")
        adquirente = adquirente_raw if isinstance(adquirente_raw, Mapping) else {}
        payload_crudo = datos.get("payload")
        payload = redactar_estructura(payload_crudo) if isinstance(payload_crudo, Mapping) else {}
        return {
            "referencia_externa": referencia,
            "tipo_documento": tipo,
            "prefijo": prefijo,
            "numero_documento": numero,
            "fecha_expedicion": str(datos.get("fecha_expedicion") or marca[:10])[:10],
            "adquirente_nombre": str(
                adquirente.get("nombre") or datos.get("adquirente_nombre") or ""
            ),
            "adquirente_doc": str(
                adquirente.get("identificacion") or datos.get("adquirente_doc") or ""
            ),
            "subtotal": float(datos.get("subtotal") or 0),
            "impuesto_valor": float(datos.get("impuesto_valor") or 0),
            "total": float(datos.get("total") or 0),
            "cufe": cufe,
            "estado_validacion": estado,
            "fecha_validacion": str(
                datos.get("fecha_validacion") or (marca if estado == "Validado" else "")
            ),
            "modalidad": str(
                datos.get("modalidad") or self.config.get("modalidad", "servicio_gratuito")
            ),
            "ambiente": str(datos.get("ambiente") or self.config.get("ambiente", "2")),
            "track_id": str(datos.get("track_id") or "").strip(),
            "codigo_respuesta": str(datos.get("codigo_respuesta") or "").strip(),
            "mensaje_respuesta": str(datos.get("mensaje_respuesta") or "").strip(),
            "ruta_pdf": ruta_pdf,
            "ruta_xml": ruta_xml,
            "qr_url": str(datos.get("qr_url") or "").strip(),
            "software_security_code": str(datos.get("software_security_code") or "").strip(),
            "observaciones": str(datos.get("observaciones") or "").strip(),
            "payload": payload,
            "usuario": usuario,
            "creado": existente["creado"] if existente else marca,
            "actualizado": marca,
        }

    def _validar_cabecera_asistida(
        self,
        referencia: str,
        existente: Mapping[str, Any] | None,
        datos: Mapping[str, Any],
    ) -> tuple[str, str, str, str]:
        tipo = str(
            datos.get("tipo_documento")
            or self.config.get("tipo_defecto", "Factura Electronica de Venta")
        )
        if tipo not in TIPOS_DOCUMENTO_DIAN:
            raise ErrorValidacionDian(f"Tipo de documento DIAN invalido: {tipo}")
        estado = str(datos.get("estado_validacion") or "Emitido")
        if estado not in ESTADOS_DIAN:
            raise ErrorValidacionDian(f"Estado DIAN invalido: {estado}")
        self._verificar_regla_anulacion(referencia, existente, estado)
        prefijo = str(datos.get("prefijo") or "").strip()
        numero = str(datos.get("numero_documento") or "").strip()
        if estado != "Pendiente de emision" and (not prefijo or not numero):
            raise ErrorValidacionDian("Debe indicar prefijo y numero del documento tributario.")
        return tipo, estado, prefijo, numero

    def _verificar_regla_anulacion(
        self,
        referencia: str,
        existente: Mapping[str, Any] | None,
        nuevo_estado: str,
    ) -> None:
        if not existente or existente["estado_validacion"] != "Validado":
            return
        if nuevo_estado != "Anulado":
            return
        if self.repo.contar_notas_anulacion(referencia) == 0:
            raise ErrorEstadoDian(
                "Un documento ya 'Validado' ante la DIAN no puede anularse directamente. "
                "Debe emitir primero una Nota Credito Electronica o Nota de Ajuste POS.",
            )

    def _verificar_evidencia(self, cufe: str, ruta_xml: str, estado: str) -> str:
        if ruta_xml:
            info = self.verificar_xml_oficial(ruta_xml)
            respuesta = info.get("respuesta_dian") or {}
            if estado == "Validado" and respuesta and not respuesta.get("validado_oficial"):
                raise ErrorValidacionDian(
                    "El ApplicationResponse del XML adjunto no fue aprobado "
                    "(ResponseCode != '02').",
                )
            if not cufe and info.get("cufe"):
                cufe = str(info["cufe"])
        if estado == "Validado" and not (cufe or ruta_xml):
            raise ErrorValidacionDian(
                "No se puede marcar como 'Validado' sin evidencia oficial "
                "(CUFE/CUDE o XML oficial).",
            )
        return cufe

    def _verificar_unicidad(self, referencia: str, registro: Mapping[str, Any]) -> None:
        clave = (
            str(registro["tipo_documento"]),
            str(registro["prefijo"]),
            str(registro["numero_documento"]),
        )
        if self.repo.existe_numero_en_otra_operacion(referencia, clave):
            raise ErrorDuplicadoDian(
                f"El documento {clave[0]} {clave[1]}-{clave[2]} ya esta asociado a otra operacion.",
            )

    def _persistir_respuesta_envio(
        self,
        contexto: _ContextoPersistenciaEnvio,
        traza: ContextoTraza,
    ) -> dict[str, Any]:
        respuesta = contexto.respuesta
        generado = contexto.generado
        estado = _mapear_estado(respuesta)
        mensaje = respuesta.mensaje_estado or respuesta.descripcion_estado
        if respuesta.errores:
            errores_txt = "; ".join(respuesta.errores)
            mensaje = f"{mensaje} | {errores_txt}".strip(" |")
        adquirente = contexto.operacion.get("adquirente")
        datos = {
            "referencia_externa": contexto.referencia,
            "tipo_documento": generado["tipo_documento"],
            "prefijo": generado["prefijo"],
            "numero_documento": generado["numero_documento"],
            "fecha_expedicion": generado["fecha_expedicion"],
            "adquirente": adquirente if isinstance(adquirente, Mapping) else {},
            "subtotal": generado["subtotal"],
            "impuesto_valor": generado["impuesto_valor"],
            "total": generado["total"],
            "cufe": generado["cufe"],
            "estado_validacion": estado,
            "fecha_validacion": respuesta.fecha_validacion,
            "modalidad": contexto.emisor.modalidad,
            "ambiente": contexto.emisor.ambiente,
            "track_id": respuesta.track_id or generado["cufe"],
            "codigo_respuesta": respuesta.codigo_estado,
            "mensaje_respuesta": mensaje,
            "ruta_xml": generado["ruta_xml"],
            "qr_url": generado["qr_url"],
            "software_security_code": generado["software_security_code"],
            "observaciones": mensaje,
            "payload": dict(contexto.operacion),
        }
        return self.registrar_asistido(datos, usuario=contexto.usuario, contexto=traza)

    def _armar_operacion_nota(
        self,
        doc_padre: Mapping[str, Any],
        datos_nota: Mapping[str, Any],
        tipo_nota: str,
    ) -> dict[str, Any]:
        payload_orig = _cargar_json_seguro(str(doc_padre.get("payload_json") or "{}"))
        numero_padre = doc_padre["numero_documento"]
        motivo_defecto = f"Ajuste documento {numero_padre}"
        lineas = (
            datos_nota.get("lineas")
            or payload_orig.get("lineas")
            or [
                {
                    "codigo": numero_padre,
                    "descripcion": datos_nota.get("motivo") or motivo_defecto,
                    "unidad": "Unidad",
                    "cantidad": 1,
                    "precio_unitario": doc_padre["subtotal"] or doc_padre["total"],
                    "subtotal": doc_padre["subtotal"] or doc_padre["total"],
                    "impuesto_valor": doc_padre["impuesto_valor"],
                    "impuesto_tarifa": 19 if doc_padre["impuesto_valor"] > 0 else 0,
                },
            ]
        )
        adquirente = (
            datos_nota.get("adquirente")
            or payload_orig.get("adquirente")
            or {
                "nombre": doc_padre["adquirente_nombre"],
                "identificacion": doc_padre["adquirente_doc"],
            }
        )
        return {
            "referencia_externa": doc_padre["referencia_externa"],
            "tipo_documento": tipo_nota,
            "prefijo": datos_nota.get("prefijo"),
            "numero_documento": datos_nota.get("numero_documento"),
            "adquirente": adquirente,
            "lineas": lineas,
            "forma_pago": payload_orig.get("forma_pago", "Contado"),
            "medio_pago": payload_orig.get("medio_pago", "Efectivo"),
            "observaciones": datos_nota.get("observaciones") or datos_nota.get("motivo") or "",
        }

    def _avanzar_consecutivo(self, tipo: str, prefijo: str, numero: str) -> None:
        if not numero.isdigit():
            return
        mapa = {
            "Factura Electronica de Venta": ("prefijo_fe", "siguiente_fe"),
            "Documento Equivalente Electronico POS": ("prefijo_pos", "siguiente_pos"),
            "Nota Credito Electronica": ("prefijo_nc", "siguiente_nc"),
            "Nota de Ajuste Documento Equivalente POS": ("prefijo_nc", "siguiente_nc"),
            "Nota Debito Electronica": ("prefijo_nd", "siguiente_nd"),
        }
        par = mapa.get(tipo)
        if not par or prefijo != self.config.get(par[0]):
            return
        siguiente = max(self.config.entero(par[1], 1), int(numero) + 1)
        self.config.actualizar({par[1]: siguiente}, persistir=True)


def _resultado_xml_como_dict(
    operacion: Mapping[str, Any],
    documento: DocumentoElectronicoDian,
    nombres: tuple[str, str, str],
    xml_bytes: bytes,
) -> dict[str, Any]:
    nombre_xml, nombre_zip, ruta_xml = nombres
    return {
        "referencia_externa": str(operacion.get("referencia_externa") or "").strip(),
        "tipo_documento": documento.tipo_documento,
        "codigo_tipo": documento.codigo_tipo,
        "prefijo": documento.prefijo,
        "numero_documento": documento.numero_consecutivo,
        "numero_completo": documento.numero_completo,
        "fecha_expedicion": documento.fecha_emision,
        "hora_expedicion": documento.hora_emision,
        "subtotal": float(documento.subtotal),
        "impuesto_valor": float(documento.valor_iva + documento.valor_inc + documento.valor_ica),
        "total": float(documento.total),
        "cufe": documento.cufe,
        "usa_cude": documento.es_documento_cude,
        "software_security_code": documento.software_security_code,
        "qr_url": documento.qr_url,
        "qr_texto": documento.qr_texto,
        "nombre_xml": nombre_xml,
        "nombre_zip": nombre_zip,
        "ruta_xml": ruta_xml,
        "xml": xml_bytes.decode("utf-8"),
    }


def _formatear_detalle_evento(registro: Mapping[str, Any]) -> str:
    tipo = registro["tipo_documento"]
    prefijo = registro["prefijo"]
    numero = registro["numero_documento"]
    cufe = registro["cufe"] or "-"
    observaciones = registro["observaciones"]
    return f"{tipo} {prefijo}-{numero} | CUFE: {cufe} | {observaciones}"


def _exigir_referencia(datos: Mapping[str, Any]) -> str:
    referencia = str(datos.get("referencia_externa") or "").strip()
    if not referencia:
        raise ErrorValidacionDian("Debe indicar 'referencia_externa' (ej. numero de venta).")
    return referencia


def _verificar_rutas(ruta_pdf: str, ruta_xml: str) -> None:
    if ruta_pdf and not os.path.exists(ruta_pdf):
        raise ErrorValidacionDian("La ruta del archivo PDF indicada no existe.")
    if ruta_xml and not os.path.exists(ruta_xml):
        raise ErrorValidacionDian("La ruta del archivo XML indicada no existe.")


def _validar_estado_nota(datos: Mapping[str, Any]) -> str:
    estado = str(datos.get("estado_validacion") or "Pendiente de emision")
    if estado not in ESTADOS_DIAN:
        raise ErrorValidacionDian(f"Estado DIAN invalido para nota: {estado}")
    ruta_oficial = str(datos.get("ruta_xml_oficial") or "").strip()
    if ruta_oficial and not os.path.exists(ruta_oficial):
        raise ErrorValidacionDian("La ruta del XML oficial de la nota no existe.")
    tiene_evidencia = bool(str(datos.get("cude_oficial") or "").strip()) or bool(ruta_oficial)
    if estado == "Validado" and not tiene_evidencia:
        raise ErrorValidacionDian(
            "No se puede marcar una nota como 'Validado' sin evidencia oficial.",
        )
    return estado


def _mapear_estado(respuesta: RespuestaTransmisionDian) -> str:
    if respuesta.es_valido and respuesta.codigo_estado == "00":
        return "Validado"
    if respuesta.exitoso and respuesta.track_id:
        return "En validacion"
    return "Rechazado"


def _construir_registro_nota(contexto: _ContextoRegistroNota) -> dict[str, Any]:
    marca = ahora_colombia()
    doc_nota = contexto.documento_nota
    referencia = doc_nota.referencia
    codigo_concepto = referencia.codigo_concepto if referencia else ""
    motivo = referencia.motivo if referencia else ""
    return {
        "documento_padre_id": contexto.documento_padre["id"],
        "referencia_externa": contexto.documento_padre["referencia_externa"],
        "tipo_documento": doc_nota.tipo_documento,
        "prefijo": doc_nota.prefijo,
        "numero_documento": doc_nota.numero_consecutivo,
        "fecha_expedicion": doc_nota.fecha_emision,
        "concepto_codigo": codigo_concepto,
        "motivo": motivo,
        "subtotal": float(doc_nota.subtotal),
        "impuesto_valor": float(doc_nota.valor_iva + doc_nota.valor_inc),
        "total": float(doc_nota.total),
        "cude": str(contexto.datos_nota.get("cude_oficial") or doc_nota.cufe).strip(),
        "estado_validacion": contexto.estado_nota,
        "fecha_validacion": marca if contexto.estado_nota == "Validado" else "",
        "ruta_xml": contexto.ruta_xml,
        "qr_url": doc_nota.qr_url,
        "usuario": contexto.usuario,
        "creado": marca,
    }


def _cargar_json_seguro(texto: str) -> dict[str, Any]:
    try:
        datos = json.loads(texto or "{}")
    except ValueError:
        return {}
    return datos if isinstance(datos, dict) else {}
