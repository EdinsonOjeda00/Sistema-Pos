# -*- coding: utf-8 -*-
"""
Configuracion general del sistema.
Aqui se guardan la moneda, los impuestos, la numeracion y los formatos de
impresion que el administrador puede cambiar desde el modulo de Configuracion.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict

RUTA_APP = os.path.dirname(os.path.abspath(__file__))

VALORES_INICIALES = {
    # Datos de la empresa
    "empresa_nombre": "REFRIGERACIONES DEL CARIBE S.A.S.",
    "empresa_nit": "900.123.456-7",
    "empresa_direccion": "Calle 30 No. 45-12, Barranquilla, Colombia",
    "empresa_telefono": "(605) 345 6789",
    "empresa_correo": "ventas@refrigeracionesdelcaribe.com",
    "empresa_ciudad": "Barranquilla",
    "empresa_logo": "",

    # Moneda e impuestos
    "moneda_simbolo": "$",
    "moneda_codigo": "COP",
    "moneda_decimales": 0,
    "impuesto_nombre": "IVA",
    "impuesto_tarifa": 19.0,
    "precios_incluyen_impuesto": "no",
    "descuento_maximo": 100.0,

    # Numeracion de documentos
    "factura_prefijo": "FV",
    "factura_siguiente": 1,
    "factura_resolucion": "",
    "compra_prefijo": "FC",

    # Formatos de impresion (mm)
    "formato_impresion": "carta",
    "ancho_papel": 216,
    "alto_papel": 279,
    "margen_izq": 10,
    "margen_der": 10,
    "margen_sup": 10,
    "margen_inf": 10,
    "orientacion": "vertical",
    "escala": 100,

    # Reglas del sistema
    "permitir_stock_negativo": "no",
    "stock_minimo_defecto": 5,
    "alerta_stock_bajo": "si",
    "permitir_cambio_precio": "si",
    "pedir_cliente": "no",
    "redondeo_total": "no",

    # Documentos comerciales
    "mensaje_agradecimiento": "!Gracias por su compra! Lo esperamos pronto.",
    "mensaje_pie": "Este documento es una factura de venta.",
    "observaciones_defecto": "",
    "mostrar_codigo_barras": "si",
}


@dataclass
class Config:
    """Configuracion persistente en un archivo JSON junto a los datos."""
    ruta: str = field(default="")

    def __post_init__(self):
        if not self.ruta:
            datos_dir = os.path.join(RUTA_APP, "datos")
            os.makedirs(datos_dir, exist_ok=True)
            self.ruta = os.path.join(datos_dir, "configuracion.json")
        self.datos = dict(VALORES_INICIALES)
        self.cargar()

    def cargar(self) -> None:
        if os.path.exists(self.ruta):
            try:
                with open(self.ruta, "r", encoding="utf-8") as fh:
                    guardado = json.load(fh)
                self.datos.update(guardado)
            except (OSError, ValueError):
                pass

    def guardar(self) -> None:
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        tmp = self.ruta + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.datos, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.ruta)

    # ------------------------------------------------------------- acceso
    def get(self, clave: str, defecto=None):
        return self.datos.get(clave, defecto)

    def set(self, clave: str, valor) -> None:
        self.datos[clave] = valor

    def actualizar(self, **kwargs) -> None:
        self.datos.update(kwargs)
        self.guardar()

    # ------------------------------------------------------------ helpers
    def flotante(self, clave: str, defecto: float = 0.0) -> float:
        try:
            return float(self.datos.get(clave, defecto))
        except (TypeError, ValueError):
            return defecto

    def entero(self, clave: str, defecto: int = 0) -> int:
        try:
            return int(float(self.datos.get(clave, defecto)))
        except (TypeError, ValueError):
            return defecto

    def booleano(self, clave: str, defecto: bool = False) -> bool:
        valor = self.datos.get(clave)
        if valor is None:
            return defecto
        return str(valor).strip().lower() in ("si", "sí", "true", "1", "yes")

    # ------------------------------------------------------------ moneda
    def formatear_moneda(self, valor: float) -> str:
        """Devuelve el valor con el formato de moneda configurado."""
        try:
            valor = float(valor or 0)
        except (TypeError, ValueError):
            valor = 0.0
        decimales = self.entero("moneda_decimales", 0)
        texto = f"{valor:,.{decimales}f}"
        texto = texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
        return f"{self.get('moneda_simbolo', '$')} {texto}"

    def formatear_numero(self, valor, decimales: int = 2) -> str:
        try:
            valor = float(valor or 0)
        except (TypeError, ValueError):
            valor = 0.0
        return f"{valor:,.{decimales}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")

    @property
    def tarifa_impuesto(self) -> float:
        return self.flotante("impuesto_tarifa", 19.0)

    @property
    def ruta_bd(self) -> str:
        datos_dir = os.path.join(RUTA_APP, "datos")
        os.makedirs(datos_dir, exist_ok=True)
        return os.path.join(datos_dir, "sistema.db")

    @property
    def ruta_respaldos(self) -> str:
        carpeta = os.path.join(RUTA_APP, "datos", "respaldos")
        os.makedirs(carpeta, exist_ok=True)
        return carpeta


CONFIG = Config()
