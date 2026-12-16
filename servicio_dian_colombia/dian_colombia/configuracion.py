"""Configuracion autonoma del servicio DIAN Colombia.

Persiste exclusivamente parametros tributarios no sensibles en JSON.
Todos los secretos (clave tecnica, PIN de software, contrasena .p12, token de
Proveedor Tecnologico y API Key local) y overrides de entorno se centralizan
en este modulo con precedencia: entorno > archivo JSON > valores por defecto.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from dian_colombia.dominio import (
    AmbienteDian,
    ConfiguracionEmisorDian,
    ModalidadDian,
    TipoDocumentoDian,
    calcular_dv_seguro,
    limpiar_nit,
)
from dian_colombia.telemetria import obtener_logger

LOG = obtener_logger(__name__)

# Claves bloqueadas de persistencia para evitar fuga accidental de credenciales.
CLAVES_PROHIBIDAS_EN_DISCO = (
    "clave_tecnica",
    "software_pin",
    "cert_password",
    "pt_token",
    "dian_password",
    "api_key",
)


class ModeloConfiguracionDian(BaseModel):
    """Esquema Pydantic validado para configuracion no sensible del servicio DIAN."""

    model_config = ConfigDict(extra="allow")

    razon_social: str = ""
    nombre_comercial: str = ""
    nit: str = ""
    dv: str = ""
    direccion: str = ""
    ciudad: str = "Bogota"
    departamento: str = "Cundinamarca"
    codigo_municipio: str = "11001"
    codigo_departamento: str = "11"
    telefono: str = ""
    correo: str = ""
    tipo_organizacion: str = "1"
    tipo_identificacion: str = "31"
    regimen: str = "Responsable de IVA"
    responsabilidades: str = "R-99-PN"
    moneda: str = "COP"
    modalidad: str = ModalidadDian.SERVICIO_GRATUITO.value
    ambiente: str = AmbienteDian.HABILITACION.value
    tipo_defecto: str = TipoDocumentoDian.FACTURA_ELECTRONICA.value
    prefijo_fe: str = "FE"
    siguiente_fe: int = Field(default=1, ge=1)
    prefijo_pos: str = "POS"
    siguiente_pos: int = Field(default=1, ge=1)
    prefijo_nc: str = "NC"
    siguiente_nc: int = Field(default=1, ge=1)
    prefijo_nd: str = "ND"
    siguiente_nd: int = Field(default=1, ge=1)
    resolucion: str = ""
    fecha_inicio_resolucion: str = ""
    fecha_fin_resolucion: str = ""
    rango_desde: int = Field(default=1, ge=1)
    rango_hasta: int = Field(default=5000, ge=1)
    software_id: str = ""
    test_set_id: str = ""
    certificado_ruta: str = ""
    pt_url: str = ""
    clave_tecnica_env: str = "DIAN_CLAVE_TECNICA"
    software_pin_env: str = "DIAN_SOFTWARE_PIN"
    cert_password_env: str = "DIAN_CERT_PASSWORD"
    pt_token_env: str = "DIAN_PT_TOKEN"
    api_host: str = "127.0.0.1"
    api_puerto: int = Field(default=8787, ge=0, le=65535)
    carpeta_datos: str = "./datos_dian"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"


VALORES_DEFECTO: dict[str, Any] = ModeloConfiguracionDian().model_dump(
    exclude={"carpeta_datos", "log_level", "log_format"},
)


class ConfiguracionServicioDian:
    """Almacen de configuracion no sensible y lector unificado de entorno DIAN.

    Attributes:
        ruta_archivo: Ruta al archivo JSON donde se persiste la configuracion.
        datos: Diccionario en memoria con los valores vigentes no sensibles.
    """

    def __init__(
        self,
        ruta_archivo: str = "",
        valores: Mapping[str, Any] | None = None,
    ) -> None:
        """Inicializa la configuracion cargando archivo JSON y entorno.

        Args:
            ruta_archivo: Ruta opcional del archivo JSON persistente.
            valores: Sobrescrituras iniciales en memoria sin persistencia inmediata.
        """
        self.ruta_archivo = ruta_archivo
        self.datos: dict[str, Any] = dict(VALORES_DEFECTO)
        if ruta_archivo and os.path.exists(ruta_archivo):
            self.cargar()
        if valores:
            self.actualizar(valores, persistir=False)

    def cargar(self) -> None:
        """Carga configuracion desde JSON en disco ignorando claves prohibidas."""
        if not self.ruta_archivo or not os.path.exists(self.ruta_archivo):
            return
        try:
            with open(self.ruta_archivo, encoding="utf-8") as archivo:
                guardado = json.load(archivo)
        except (OSError, ValueError) as error:
            LOG.warning("configuracion_dian_ilegible", ruta=self.ruta_archivo, error=str(error))
            return
        if isinstance(guardado, dict):
            limpio = self._filtrar_claves_seguras(guardado)
            self.datos.update(limpio)

    def guardar(self) -> None:
        """Persiste en disco la configuracion de forma atomica y sin secretos."""
        if not self.ruta_archivo:
            return
        carpeta = os.path.dirname(os.path.abspath(self.ruta_archivo))
        os.makedirs(carpeta, exist_ok=True)
        seguro = self._filtrar_claves_seguras(self.datos)
        temporal = f"{self.ruta_archivo}.tmp"
        with open(temporal, "w", encoding="utf-8") as archivo:
            json.dump(seguro, archivo, ensure_ascii=False, indent=2)
        os.replace(temporal, self.ruta_archivo)

    def actualizar(
        self,
        cambios: Mapping[str, Any],
        persistir: bool = True,
    ) -> dict[str, Any]:
        """Actualiza parametros no sensibles en memoria y opcionalmente en disco.

        Args:
            cambios: Pares clave-valor a actualizar.
            persistir: Si es True guarda inmediatamente en el archivo JSON.

        Returns:
            Copia del diccionario de configuracion actualizado.
        """
        self.datos.update(self._filtrar_claves_seguras(cambios))
        if persistir:
            self.guardar()
        return dict(self.datos)

    def get(self, clave: str, defecto: object = None) -> Any:
        """Obtiene un valor de configuracion o el valor por defecto indicado.

        Args:
            clave: Nombre del parametro consultado.
            defecto: Valor a devolver cuando la clave no existe.

        Returns:
            Valor almacenado o ``defecto``.
        """
        return self.datos.get(clave, defecto)

    def entero(self, clave: str, defecto: int = 0) -> int:
        """Convierte a entero un valor de configuracion con respaldo seguro.

        Args:
            clave: Nombre del parametro consultado.
            defecto: Valor de respaldo ante datos no numericos.

        Returns:
            Valor convertido a entero.
        """
        try:
            return int(float(self.datos.get(clave, defecto)))
        except TypeError, ValueError:
            return defecto

    def leer_secreto(self, clave_env: str, defecto_env: str) -> str:
        """Lee un secreto exclusivamente desde variables de entorno.

        Args:
            clave_env: Clave en configuracion que indica el nombre de la variable.
            defecto_env: Nombre de variable de entorno por defecto.

        Returns:
            Valor de la variable de entorno o cadena vacia.
        """
        nombre_variable = str(self.datos.get(clave_env) or defecto_env).strip()
        return os.environ.get(nombre_variable, "").strip()

    def obtener_api_key(self, respaldo: str = "") -> str:
        """Retorna el token API Key priorizando entorno sobre valor explicito.

        Args:
            respaldo: Valor explicito en memoria cuando no viene en entorno.

        Returns:
            Token configurado o cadena vacia.
        """
        if respaldo:
            return respaldo.strip()
        return os.environ.get("DIAN_API_KEY", "").strip()

    def obtener_opciones_servidor(self) -> ModeloConfiguracionDian:
        """Resuelve opciones del servidor aplicando precedencia entorno > JSON > default.

        Returns:
            Modelo validado con host, puerto, carpeta de datos y nivel de log.
        """
        puerto_base = self.entero("api_puerto", 8787)
        puerto_env = os.environ.get("DIAN_API_PORT", "").strip()
        puerto = self._parsear_puerto(puerto_env, puerto_base)
        host = os.environ.get("DIAN_API_HOST", "").strip() or str(
            self.datos.get("api_host") or "127.0.0.1"
        )
        carpeta = os.environ.get("DIAN_DATA_DIR", "").strip() or "./datos_dian"
        nivel_log = os.environ.get("DIAN_LOG_LEVEL", "").strip() or "INFO"
        formato_raw = os.environ.get("DIAN_LOG_FORMAT", "").strip().lower()
        formato_log: Literal["json", "console"] = "console" if formato_raw == "console" else "json"
        return ModeloConfiguracionDian(
            **{
                **self.datos,
                "api_host": host,
                "api_puerto": puerto,
                "carpeta_datos": carpeta,
                "log_level": nivel_log,
                "log_format": formato_log,
            },
        )

    def emisor(self) -> ConfiguracionEmisorDian:
        """Construye la estructura inmutable de configuracion fiscal del emisor.

        Returns:
            Instancia de ConfiguracionEmisorDian con valores saneados.
        """
        nit = self._texto("nit")
        dv = self._texto("dv") or (calcular_dv_seguro(nit) if limpiar_nit(nit) else "")
        razon_social = self._texto("razon_social") or self._texto("nombre_comercial")
        nombre_comercial = self._texto("nombre_comercial") or razon_social
        return ConfiguracionEmisorDian(
            razon_social=razon_social,
            nombre_comercial=nombre_comercial,
            nit=nit,
            dv=dv,
            direccion=self._texto("direccion"),
            ciudad=self._texto("ciudad"),
            departamento=self._texto("departamento"),
            correo=self._texto("correo"),
            telefono=self._texto("telefono"),
            codigo_municipio=self._texto("codigo_municipio", "11001"),
            codigo_departamento=self._texto("codigo_departamento", "11"),
            tipo_organizacion=self._texto("tipo_organizacion", "1"),
            tipo_identificacion=self._texto("tipo_identificacion", "31"),
            regimen=self._texto("regimen", "Responsable de IVA"),
            responsabilidades=self._texto("responsabilidades", "R-99-PN"),
            modalidad=self._texto("modalidad", ModalidadDian.SERVICIO_GRATUITO.value),
            ambiente=self._texto("ambiente", AmbienteDian.HABILITACION.value),
            prefijo=self._texto("prefijo_fe", "FE"),
            resolucion=self._texto("resolucion"),
            fecha_inicio_resolucion=self._texto("fecha_inicio_resolucion"),
            fecha_fin_resolucion=self._texto("fecha_fin_resolucion"),
            rango_desde=self.entero("rango_desde", 1),
            rango_hasta=self.entero("rango_hasta", 5000),
            software_id=self._texto("software_id"),
            test_set_id=self._texto("test_set_id"),
            certificado_ruta=self._texto("certificado_ruta"),
        )

    def _texto(self, clave: str, defecto: str = "") -> str:
        return str(self.datos.get(clave) or defecto).strip()

    @staticmethod
    def _filtrar_claves_seguras(origen: Mapping[str, Any]) -> dict[str, Any]:
        return {
            clave: valor
            for clave, valor in origen.items()
            if clave not in CLAVES_PROHIBIDAS_EN_DISCO
        }

    @staticmethod
    def _parsear_puerto(valor_env: str, respaldo: int) -> int:
        if not valor_env:
            return respaldo
        try:
            puerto = int(valor_env)
        except ValueError:
            LOG.warning("puerto_entorno_invalido", valor=valor_env, respaldo=respaldo)
            return respaldo
        return puerto if 0 <= puerto <= 65535 else respaldo
