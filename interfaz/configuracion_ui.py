# -*- coding: utf-8 -*-
"""Configuracion de la empresa, impuestos, numeracion y documentos."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import aviso, boton, campo, confirmar, error, titulo_seccion
from impresion import ETIQUETAS_FORMATO


class PanelConfiguracion(QWidget):
    """Toda la configuracion del sistema, editable por el administrador."""

    cambio = None

    def __init__(self, seguridad, usuario: str, parent=None, al_guardar=None):
        super().__init__(parent)
        self.seguridad = seguridad
        self.usuario = usuario
        self.al_guardar = al_guardar
        self._construir()
        self._cargar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        self.tabs = QTabWidget()
        principal.addWidget(self.tabs, 1)

        # --- Pestana empresa
        empresa = QWidget()
        caja_empresa = QVBoxLayout(empresa)
        caja_empresa.setContentsMargins(14, 14, 14, 14)
        caja_empresa.setSpacing(10)
        rejilla_empresa = QGridLayout()
        rejilla_empresa.setHorizontalSpacing(14)
        rejilla_empresa.setVerticalSpacing(10)
        self.campo_nombre = QLineEdit()
        self.campo_nit = QLineEdit()
        self.campo_direccion = QLineEdit()
        self.campo_telefono = QLineEdit()
        self.campo_correo = QLineEdit()
        self.campo_ciudad = QLineEdit()
        campos_empresa = [
            ("Nombre comercial o razon social", self.campo_nombre, 0, 0, 2),
            ("NIT o identificacion tributaria", self.campo_nit, 1, 0),
            ("Telefono", self.campo_telefono, 1, 1),
            ("Direccion", self.campo_direccion, 2, 0, 2),
            ("Ciudad", self.campo_ciudad, 3, 0),
            ("Correo electronico", self.campo_correo, 3, 1),
        ]
        for etiqueta, widget, fila, columna, *resto in campos_empresa:
            extension = resto[0] if resto else 1
            rejilla_empresa.addWidget(QLabel(etiqueta), fila, columna * 2)
            rejilla_empresa.addWidget(widget, fila, columna * 2 + 1, 1, extension * 2 - 1)
        caja_empresa.addLayout(rejilla_empresa)

        fila_logo = QHBoxLayout()
        self.etiqueta_logo = QLabel("Sin logotipo cargado")
        self.etiqueta_logo.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        cargar_logo = boton("Seleccionar logotipo", "secundario")
        cargar_logo.clicked.connect(self._cargar_logo)
        quitar_logo = boton("Quitar logotipo", "secundario")
        quitar_logo.clicked.connect(self._quitar_logo)
        fila_logo.addWidget(cargar_logo)
        fila_logo.addWidget(quitar_logo)
        fila_logo.addWidget(self.etiqueta_logo, 1)
        caja_empresa.addWidget(titulo_seccion("Logotipo de la empresa"))
        caja_empresa.addLayout(fila_logo)
        caja_empresa.addStretch()
        self.tabs.addTab(empresa, "Empresa")

        # --- Pestana impuestos y moneda
        impuestos = QWidget()
        caja_imp = QVBoxLayout(impuestos)
        caja_imp.setContentsMargins(14, 14, 14, 14)
        caja_imp.setSpacing(10)
        rejilla_imp = QGridLayout()
        rejilla_imp.setHorizontalSpacing(14)
        rejilla_imp.setVerticalSpacing(10)
        self.campo_impuesto_nombre = QLineEdit()
        self.campo_impuesto_tarifa = QDoubleSpinBox()
        self.campo_impuesto_tarifa.setRange(0, 100)
        self.campo_impuesto_tarifa.setDecimals(2)
        self.campo_impuesto_tarifa.setSuffix(" %")
        self.campo_moneda_simbolo = QLineEdit()
        self.campo_moneda_codigo = QLineEdit()
        self.campo_moneda_decimales = QSpinBox()
        self.campo_moneda_decimales.setRange(0, 4)
        self.campo_descuento_max = QDoubleSpinBox()
        self.campo_descuento_max.setRange(0, 100)
        self.campo_descuento_max.setDecimals(2)
        self.campo_descuento_max.setSuffix(" %")
        campos_imp = [
            ("Nombre del impuesto", self.campo_impuesto_nombre, 0, 0),
            ("Tarifa del impuesto", self.campo_impuesto_tarifa, 0, 1),
            ("Simbolo de la moneda", self.campo_moneda_simbolo, 1, 0),
            ("Codigo de la moneda", self.campo_moneda_codigo, 1, 1),
            ("Decimales en los precios", self.campo_moneda_decimales, 2, 0),
            ("Descuento maximo permitido", self.campo_descuento_max, 2, 1),
        ]
        for etiqueta, widget, fila, columna in campos_imp:
            rejilla_imp.addWidget(QLabel(etiqueta), fila, columna * 2)
            rejilla_imp.addWidget(widget, fila, columna * 2 + 1)
        caja_imp.addLayout(rejilla_imp)

        self.check_precios_iva = QCheckBox(
            "Los precios de venta ya incluyen el impuesto")
        self.check_redondeo = QCheckBox(
            "Redondear el total de la factura a la unidad de moneda")
        self.check_stock_negativo = QCheckBox(
            "Permitir vender sin existencias (no recomendado)")
        self.check_pedir_cliente = QCheckBox(
            "Exigir cliente registrado en cada factura")
        self.check_imprimir_auto = QCheckBox(
            "Abrir la vista previa de impresion automaticamente al cobrar")
        for casilla in (self.check_precios_iva, self.check_redondeo,
                        self.check_stock_negativo, self.check_pedir_cliente,
                        self.check_imprimir_auto):
            caja_imp.addWidget(casilla)
        caja_imp.addStretch()
        self.tabs.addTab(impuestos, "Impuestos y moneda")

        # --- Pestana numeracion y documentos
        documentos = QWidget()
        caja_doc = QVBoxLayout(documentos)
        caja_doc.setContentsMargins(14, 14, 14, 14)
        caja_doc.setSpacing(10)
        rejilla_doc = QGridLayout()
        rejilla_doc.setHorizontalSpacing(14)
        rejilla_doc.setVerticalSpacing(10)
        self.campo_factura_prefijo = QLineEdit()
        self.campo_factura_siguiente = QSpinBox()
        self.campo_factura_siguiente.setRange(1, 9_999_999)
        self.campo_compra_prefijo = QLineEdit()
        self.campo_resolucion = QLineEdit()
        self.campo_resolucion.setPlaceholderText(
            "Resolucion DIAN u otra autorizacion de facturacion")
        campos_doc = [
            ("Prefijo de facturas", self.campo_factura_prefijo, 0, 0),
            ("Siguiente numero de factura", self.campo_factura_siguiente, 0, 1),
            ("Prefijo de compras", self.campo_compra_prefijo, 1, 0),
            ("Resolucion o autorizacion", self.campo_resolucion, 2, 0, 2),
        ]
        for etiqueta, widget, fila, columna, *resto in campos_doc:
            extension = resto[0] if resto else 1
            rejilla_doc.addWidget(QLabel(etiqueta), fila, columna * 2)
            rejilla_doc.addWidget(widget, fila, columna * 2 + 1, 1, extension * 2 - 1)
        caja_doc.addLayout(rejilla_doc)
        self.campo_agradecimiento = QLineEdit()
        self.campo_pie = QLineEdit()
        self.campo_observaciones_defecto = QPlainTextEdit()
        self.campo_observaciones_defecto.setMaximumHeight(80)
        self.check_barras = QCheckBox("Incluir el codigo de barras de la factura al imprimir")
        caja_doc.addWidget(campo("Mensaje de agradecimiento", self.campo_agradecimiento))
        caja_doc.addWidget(campo("Texto al pie del documento", self.campo_pie))
        caja_doc.addWidget(campo("Observaciones por defecto en la factura",
                                 self.campo_observaciones_defecto))
        caja_doc.addWidget(self.check_barras)
        caja_doc.addStretch()
        self.tabs.addTab(documentos, "Numeracion y documentos")

        # --- Pestana impresion
        impresion = QWidget()
        caja_pr = QVBoxLayout(impresion)
        caja_pr.setContentsMargins(14, 14, 14, 14)
        caja_pr.setSpacing(10)
        rejilla_pr = QGridLayout()
        rejilla_pr.setHorizontalSpacing(14)
        rejilla_pr.setVerticalSpacing(10)
        self.combo_formato = QComboBox()
        for clave, etiqueta in ETIQUETAS_FORMATO.items():
            self.combo_formato.addItem(etiqueta, clave)
        self.combo_formato.addItem("Personalizado", "personalizado")
        self.combo_orientacion = QComboBox()
        self.combo_orientacion.addItem("Vertical", "vertical")
        self.combo_orientacion.addItem("Horizontal", "horizontal")
        self.campo_ancho = QDoubleSpinBox()
        self.campo_ancho.setRange(40, 500)
        self.campo_ancho.setSuffix(" mm")
        self.campo_alto = QDoubleSpinBox()
        self.campo_alto.setRange(40, 1000)
        self.campo_alto.setSuffix(" mm")
        self.campo_escala = QSpinBox()
        self.campo_escala.setRange(50, 150)
        self.campo_escala.setSuffix(" %")
        self.campo_margen_izq = QDoubleSpinBox()
        self.campo_margen_izq.setRange(0, 60)
        self.campo_margen_izq.setSuffix(" mm")
        self.campo_margen_der = QDoubleSpinBox()
        self.campo_margen_der.setRange(0, 60)
        self.campo_margen_der.setSuffix(" mm")
        self.campo_margen_sup = QDoubleSpinBox()
        self.campo_margen_sup.setRange(0, 60)
        self.campo_margen_sup.setSuffix(" mm")
        self.campo_margen_inf = QDoubleSpinBox()
        self.campo_margen_inf.setRange(0, 60)
        self.campo_margen_inf.setSuffix(" mm")
        campos_pr = [
            ("Tamano de papel", self.combo_formato, 0, 0),
            ("Orientacion", self.combo_orientacion, 0, 1),
            ("Ancho del papel (personalizado)", self.campo_ancho, 1, 0),
            ("Alto del papel (personalizado)", self.campo_alto, 1, 1),
            ("Escala de impresion", self.campo_escala, 2, 0),
            ("Margen izquierdo", self.campo_margen_izq, 3, 0),
            ("Margen derecho", self.campo_margen_der, 3, 1),
            ("Margen superior", self.campo_margen_sup, 4, 0),
            ("Margen inferior", self.campo_margen_inf, 4, 1),
        ]
        for etiqueta, widget, fila, columna in campos_pr:
            rejilla_pr.addWidget(QLabel(etiqueta), fila, columna * 2)
            rejilla_pr.addWidget(widget, fila, columna * 2 + 1)
        caja_pr.addLayout(rejilla_pr)

        ayuda = QLabel(
            "La impresion usa el cuadro de dialogo del sistema operativo, por lo que "
            "puede elegir cualquier impresora instalada: laser, de inyeccion de tinta o "
            "tiquetera POS de 58 mm y 80 mm, con su propia configuracion de papel.")
        ayuda.setWordWrap(True)
        ayuda.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9.5pt;")
        caja_pr.addWidget(ayuda)
        caja_pr.addStretch()
        self.tabs.addTab(impresion, "Impresion")

        # Botones
        pie = QHBoxLayout()
        info = QLabel("Los cambios se guardan en la configuracion del sistema.")
        info.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        pie.addWidget(info)
        pie.addStretch()
        recargar = boton("Descartar cambios", "secundario")
        recargar.clicked.connect(self._cargar)
        guardar = boton("Guardar configuracion", "exito")
        guardar.clicked.connect(self._guardar)
        pie.addWidget(recargar)
        pie.addWidget(guardar)
        principal.addLayout(pie)

    # ------------------------------------------------------------ carga
    def _cargar(self) -> None:
        self.campo_nombre.setText(CONFIG.get("empresa_nombre", ""))
        self.campo_nit.setText(CONFIG.get("empresa_nit", ""))
        self.campo_direccion.setText(CONFIG.get("empresa_direccion", ""))
        self.campo_telefono.setText(CONFIG.get("empresa_telefono", ""))
        self.campo_correo.setText(CONFIG.get("empresa_correo", ""))
        self.campo_ciudad.setText(CONFIG.get("empresa_ciudad", ""))
        logo = CONFIG.get("empresa_logo", "")
        self.etiqueta_logo.setText(os.path.basename(logo) if logo and os.path.exists(logo)
                                   else "Sin logotipo cargado")

        self.campo_impuesto_nombre.setText(CONFIG.get("impuesto_nombre", "IVA"))
        self.campo_impuesto_tarifa.setValue(CONFIG.tarifa_impuesto)
        self.campo_moneda_simbolo.setText(CONFIG.get("moneda_simbolo", "$"))
        self.campo_moneda_codigo.setText(CONFIG.get("moneda_codigo", "COP"))
        self.campo_moneda_decimales.setValue(CONFIG.entero("moneda_decimales", 0))
        self.campo_descuento_max.setValue(CONFIG.flotante("descuento_maximo", 100))
        self.check_precios_iva.setChecked(CONFIG.booleano("precios_incluyen_impuesto"))
        self.check_redondeo.setChecked(CONFIG.booleano("redondeo_total"))
        self.check_stock_negativo.setChecked(CONFIG.booleano("permitir_stock_negativo"))
        self.check_pedir_cliente.setChecked(CONFIG.booleano("pedir_cliente"))
        self.check_imprimir_auto.setChecked(CONFIG.booleano("imprimir_automatico"))

        self.campo_factura_prefijo.setText(CONFIG.get("factura_prefijo", "FV"))
        self.campo_factura_siguiente.setValue(CONFIG.entero("factura_siguiente", 1))
        self.campo_compra_prefijo.setText(CONFIG.get("compra_prefijo", "FC"))
        self.campo_resolucion.setText(CONFIG.get("factura_resolucion", ""))
        self.campo_agradecimiento.setText(CONFIG.get("mensaje_agradecimiento", ""))
        self.campo_pie.setText(CONFIG.get("mensaje_pie", ""))
        self.campo_observaciones_defecto.setPlainText(
            CONFIG.get("observaciones_defecto", ""))
        self.check_barras.setChecked(CONFIG.booleano("mostrar_codigo_barras", True))

        indice = self.combo_formato.findData(CONFIG.get("formato_impresion", "carta"))
        self.combo_formato.setCurrentIndex(max(indice, 0))
        indice = self.combo_orientacion.findData(CONFIG.get("orientacion", "vertical"))
        self.combo_orientacion.setCurrentIndex(max(indice, 0))
        self.campo_ancho.setValue(CONFIG.flotante("ancho_papel", 216))
        self.campo_alto.setValue(CONFIG.flotante("alto_papel", 279))
        self.campo_escala.setValue(CONFIG.entero("escala", 100))
        self.campo_margen_izq.setValue(CONFIG.flotante("margen_izq", 10))
        self.campo_margen_der.setValue(CONFIG.flotante("margen_der", 10))
        self.campo_margen_sup.setValue(CONFIG.flotante("margen_sup", 10))
        self.campo_margen_inf.setValue(CONFIG.flotante("margen_inf", 10))

    def _cargar_logo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar logotipo", os.path.expanduser("~"),
            "Imagenes (*.png *.jpg *.jpeg *.bmp *.gif)")
        if not ruta:
            return
        CONFIG.set("empresa_logo", ruta)
        self.etiqueta_logo.setText(os.path.basename(ruta))

    def _quitar_logo(self) -> None:
        CONFIG.set("empresa_logo", "")
        self.etiqueta_logo.setText("Sin logotipo cargado")

    # ------------------------------------------------------------ guardado
    def _guardar(self) -> None:
        if not self.campo_nombre.text().strip():
            error(self, "El nombre de la empresa no puede quedar vacio.")
            return
        if self.campo_factura_siguiente.value() < 1:
            error(self, "El siguiente numero de factura debe ser mayor que cero.")
            return
        CONFIG.actualizar(
            empresa_nombre=self.campo_nombre.text().strip(),
            empresa_nit=self.campo_nit.text().strip(),
            empresa_direccion=self.campo_direccion.text().strip(),
            empresa_telefono=self.campo_telefono.text().strip(),
            empresa_correo=self.campo_correo.text().strip(),
            empresa_ciudad=self.campo_ciudad.text().strip(),
            impuesto_nombre=self.campo_impuesto_nombre.text().strip() or "IVA",
            impuesto_tarifa=self.campo_impuesto_tarifa.value(),
            moneda_simbolo=self.campo_moneda_simbolo.text().strip() or "$",
            moneda_codigo=self.campo_moneda_codigo.text().strip() or "COP",
            moneda_decimales=self.campo_moneda_decimales.value(),
            descuento_maximo=self.campo_descuento_max.value(),
            precios_incluyen_impuesto="si" if self.check_precios_iva.isChecked() else "no",
            redondeo_total="si" if self.check_redondeo.isChecked() else "no",
            permitir_stock_negativo="si" if self.check_stock_negativo.isChecked() else "no",
            pedir_cliente="si" if self.check_pedir_cliente.isChecked() else "no",
            imprimir_automatico="si" if self.check_imprimir_auto.isChecked() else "no",
            factura_prefijo=self.campo_factura_prefijo.text().strip() or "FV",
            factura_siguiente=self.campo_factura_siguiente.value(),
            compra_prefijo=self.campo_compra_prefijo.text().strip() or "FC",
            factura_resolucion=self.campo_resolucion.text().strip(),
            mensaje_agradecimiento=self.campo_agradecimiento.text().strip(),
            mensaje_pie=self.campo_pie.text().strip(),
            observaciones_defecto=self.campo_observaciones_defecto.toPlainText().strip(),
            mostrar_codigo_barras="si" if self.check_barras.isChecked() else "no",
            formato_impresion=self.combo_formato.currentData(),
            orientacion=self.combo_orientacion.currentData(),
            ancho_papel=self.campo_ancho.value(),
            alto_papel=self.campo_alto.value(),
            escala=self.campo_escala.value(),
            margen_izq=self.campo_margen_izq.value(),
            margen_der=self.campo_margen_der.value(),
            margen_sup=self.campo_margen_sup.value(),
            margen_inf=self.campo_margen_inf.value(),
        )
        self.seguridad.registrar(self.usuario, "Cambio de configuracion", "CONFIGURACION",
                                 "Configuracion general actualizada")
        if self.al_guardar:
            self.al_guardar()
        aviso(self, "Configuracion guardada correctamente.")
