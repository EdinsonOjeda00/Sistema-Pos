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
        self.campo_razon_social = QLineEdit()
        self.campo_nit = QLineEdit()
        self.campo_dv = QLineEdit()
        self.campo_dv.setMaximumWidth(60)
        self.campo_direccion = QLineEdit()
        self.campo_telefono = QLineEdit()
        self.campo_correo = QLineEdit()
        self.campo_ciudad = QLineEdit()
        self.campo_departamento = QLineEdit()
        self.campo_zona_horaria = QLineEdit()
        self.combo_regimen = QComboBox()
        self.combo_regimen.setEditable(True)
        self.combo_regimen.addItems([
            "Responsable de IVA",
            "No responsable de IVA",
            "Regimen Simple de Tributacion",
            "Gran Contribuyente",
        ])
        self.campo_responsabilidades = QLineEdit()
        campos_empresa = [
            ("Nombre comercial *", self.campo_nombre, 0, 0, 2),
            ("Razon social", self.campo_razon_social, 1, 0, 2),
            ("NIT / Identificacion", self.campo_nit, 2, 0),
            ("Digito verificacion (DV)", self.campo_dv, 2, 1),
            ("Direccion", self.campo_direccion, 3, 0, 2),
            ("Ciudad", self.campo_ciudad, 4, 0),
            ("Departamento", self.campo_departamento, 4, 1),
            ("Telefono", self.campo_telefono, 5, 0),
            ("Correo electronico", self.campo_correo, 5, 1),
            ("Regimen tributario", self.combo_regimen, 6, 0),
            ("Responsabilidades fiscales", self.campo_responsabilidades, 6, 1),
            ("Zona horaria", self.campo_zona_horaria, 7, 0),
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
        caja_doc.addWidget(titulo_seccion("Numeracion interna independiente"))
        rejilla_doc = QGridLayout()
        rejilla_doc.setHorizontalSpacing(14)
        rejilla_doc.setVerticalSpacing(8)
        self.campo_factura_prefijo = QLineEdit()
        self.campo_factura_siguiente = QSpinBox()
        self.campo_factura_siguiente.setRange(1, 9_999_999)
        self.campo_compra_prefijo = QLineEdit()
        self.campo_cotizacion_prefijo = QLineEdit()
        self.campo_orden_prefijo = QLineEdit()
        self.campo_devolucion_prefijo = QLineEdit()
        self.campo_recibo_prefijo = QLineEdit()
        self.campo_resolucion = QLineEdit()
        self.campo_resolucion.setPlaceholderText(
            "Nota interna o autorizacion comercial")
        campos_doc = [
            ("Prefijo de ventas (POS)", self.campo_factura_prefijo, 0, 0),
            ("Siguiente numero de venta", self.campo_factura_siguiente, 0, 1),
            ("Prefijo de cotizaciones", self.campo_cotizacion_prefijo, 1, 0),
            ("Prefijo de compras", self.campo_compra_prefijo, 1, 1),
            ("Prefijo de ordenes de compra", self.campo_orden_prefijo, 2, 0),
            ("Prefijo de devoluciones", self.campo_devolucion_prefijo, 2, 1),
            ("Prefijo de recibos de caja", self.campo_recibo_prefijo, 3, 0),
            ("Autorizacion comercial", self.campo_resolucion, 3, 1),
        ]
        for etiqueta, widget, fila, columna, *resto in campos_doc:
            extension = resto[0] if resto else 1
            rejilla_doc.addWidget(QLabel(etiqueta), fila, columna * 2)
            rejilla_doc.addWidget(widget, fila, columna * 2 + 1, 1, extension * 2 - 1)
        caja_doc.addLayout(rejilla_doc)

        caja_doc.addWidget(titulo_seccion("Numeracion tributaria DIAN (separada)"))
        rejilla_dian = QGridLayout()
        rejilla_dian.setHorizontalSpacing(14)
        rejilla_dian.setVerticalSpacing(8)
        self.combo_dian_modalidad = QComboBox()
        self.combo_dian_modalidad.addItem("Servicio Gratuito DIAN (Asistido)", "servicio_gratuito")
        self.combo_dian_modalidad.addItem("Software Propio Habilitado", "software_propio")
        self.combo_dian_modalidad.addItem("Proveedor Tecnologico", "proveedor_tecnologico")
        self.combo_dian_tipo = QComboBox()
        self.combo_dian_tipo.addItems([
            "Factura Electronica de Venta",
            "Documento Equivalente Electronico POS",
        ])
        self.campo_dian_prefijo = QLineEdit()
        self.campo_dian_siguiente = QSpinBox()
        self.campo_dian_siguiente.setRange(1, 9_999_999)
        self.campo_dian_resolucion = QLineEdit()
        self.campo_dian_rango_desde = QSpinBox()
        self.campo_dian_rango_desde.setRange(1, 99_999_999)
        self.campo_dian_rango_hasta = QSpinBox()
        self.campo_dian_rango_hasta.setRange(1, 99_999_999)
        campos_dian = [
            ("Modalidad DIAN", self.combo_dian_modalidad, 0, 0),
            ("Tipo documento por defecto", self.combo_dian_tipo, 0, 1),
            ("Prefijo tributario DIAN", self.campo_dian_prefijo, 1, 0),
            ("Consecutivo DIAN sugerido", self.campo_dian_siguiente, 1, 1),
            ("Resolucion DIAN", self.campo_dian_resolucion, 2, 0, 2),
            ("Rango autorizado desde", self.campo_dian_rango_desde, 3, 0),
            ("Rango autorizado hasta", self.campo_dian_rango_hasta, 3, 1),
        ]
        for etiqueta, widget, fila, columna, *resto in campos_dian:
            extension = resto[0] if resto else 1
            rejilla_dian.addWidget(QLabel(etiqueta), fila, columna * 2)
            rejilla_dian.addWidget(widget, fila, columna * 2 + 1, 1, extension * 2 - 1)
        caja_doc.addLayout(rejilla_dian)

        self.campo_agradecimiento = QLineEdit()
        self.campo_pie = QLineEdit()
        self.campo_observaciones_defecto = QPlainTextEdit()
        self.campo_observaciones_defecto.setMaximumHeight(65)
        self.check_barras = QCheckBox("Incluir el codigo de barras de la factura al imprimir")
        caja_doc.addWidget(campo("Mensaje de agradecimiento", self.campo_agradecimiento))
        caja_doc.addWidget(campo("Texto al pie del documento", self.campo_pie))
        caja_doc.addWidget(campo("Observaciones por defecto en la factura",
                                 self.campo_observaciones_defecto))
        caja_doc.addWidget(self.check_barras)
        caja_doc.addStretch()
        self.tabs.addTab(documentos, "Numeracion y DIAN")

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

        # --- Pestana respaldos y reglas avanzadas
        respaldo_tab = QWidget()
        caja_resp = QVBoxLayout(respaldo_tab)
        caja_resp.setContentsMargins(14, 14, 14, 14)
        caja_resp.setSpacing(10)
        self.check_respaldo_auto = QCheckBox(
            "Crear copia de seguridad automatica al salir del sistema")
        caja_resp.addWidget(self.check_respaldo_auto)
        fila_ext = QHBoxLayout()
        self.campo_respaldo_externo = QLineEdit()
        self.campo_respaldo_externo.setPlaceholderText(
            "Opcional: ruta externa (USB, disco secundario o carpeta sincronizada)")
        elegir_ext = boton("Seleccionar carpeta", "secundario")
        elegir_ext.clicked.connect(self._elegir_carpeta_externa)
        fila_ext.addWidget(self.campo_respaldo_externo, 1)
        fila_ext.addWidget(elegir_ext)
        caja_resp.addWidget(QLabel("Ubicacion externa adicional para respaldos"))
        caja_resp.addLayout(fila_ext)
        self.campo_dias_sin_mov = QSpinBox()
        self.campo_dias_sin_mov.setRange(1, 365)
        self.campo_dias_sin_mov.setSuffix(" dias")
        caja_resp.addWidget(campo("Alerta de productos sin movimiento despues de",
                                  self.campo_dias_sin_mov))
        caja_resp.addStretch()
        self.tabs.addTab(respaldo_tab, "Respaldos y alertas")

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
        self.campo_razon_social.setText(CONFIG.get("empresa_razon_social", ""))
        self.campo_nit.setText(CONFIG.get("empresa_nit", ""))
        self.campo_dv.setText(CONFIG.get("empresa_dv", ""))
        self.campo_direccion.setText(CONFIG.get("empresa_direccion", ""))
        self.campo_telefono.setText(CONFIG.get("empresa_telefono", ""))
        self.campo_correo.setText(CONFIG.get("empresa_correo", ""))
        self.campo_ciudad.setText(CONFIG.get("empresa_ciudad", ""))
        self.campo_departamento.setText(CONFIG.get("empresa_departamento", ""))
        self.campo_zona_horaria.setText(CONFIG.get("zona_horaria", "America/Bogota"))
        self.combo_regimen.setCurrentText(CONFIG.get("empresa_regimen", "Responsable de IVA"))
        self.campo_responsabilidades.setText(CONFIG.get("empresa_responsabilidades", ""))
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
        self.campo_cotizacion_prefijo.setText(CONFIG.get("cotizacion_prefijo", "COT"))
        self.campo_orden_prefijo.setText(CONFIG.get("orden_prefijo", "OC"))
        self.campo_devolucion_prefijo.setText(CONFIG.get("devolucion_prefijo", "DEV"))
        self.campo_recibo_prefijo.setText(CONFIG.get("recibo_caja_prefijo", "RC"))
        self.campo_resolucion.setText(CONFIG.get("factura_resolucion", ""))
        idx_mod = self.combo_dian_modalidad.findData(
            CONFIG.get("dian_modalidad", "servicio_gratuito"))
        self.combo_dian_modalidad.setCurrentIndex(max(idx_mod, 0))
        self.combo_dian_tipo.setCurrentText(
            CONFIG.get("dian_tipo_defecto", "Factura Electronica de Venta"))
        self.campo_dian_prefijo.setText(CONFIG.get("dian_prefijo", "FE"))
        self.campo_dian_siguiente.setValue(CONFIG.entero("dian_siguiente", 1))
        self.campo_dian_resolucion.setText(CONFIG.get("dian_resolucion", ""))
        self.campo_dian_rango_desde.setValue(CONFIG.entero("dian_rango_desde", 1))
        self.campo_dian_rango_hasta.setValue(CONFIG.entero("dian_rango_hasta", 5000))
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
        self.check_respaldo_auto.setChecked(CONFIG.booleano("respaldo_automatico", True))
        self.campo_respaldo_externo.setText(CONFIG.get("respaldo_carpeta_externa", ""))
        self.campo_dias_sin_mov.setValue(CONFIG.entero("dias_sin_movimiento_alerta", 30))

    def _elegir_carpeta_externa(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(
            self, "Seleccionar carpeta externa de respaldos", os.path.expanduser("~"))
        if carpeta:
            self.campo_respaldo_externo.setText(carpeta)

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
            empresa_razon_social=self.campo_razon_social.text().strip() or self.campo_nombre.text().strip(),
            empresa_nit=self.campo_nit.text().strip(),
            empresa_dv=self.campo_dv.text().strip(),
            empresa_direccion=self.campo_direccion.text().strip(),
            empresa_telefono=self.campo_telefono.text().strip(),
            empresa_correo=self.campo_correo.text().strip(),
            empresa_ciudad=self.campo_ciudad.text().strip(),
            empresa_departamento=self.campo_departamento.text().strip(),
            zona_horaria=self.campo_zona_horaria.text().strip() or "America/Bogota",
            empresa_regimen=self.combo_regimen.currentText().strip(),
            empresa_responsabilidades=self.campo_responsabilidades.text().strip(),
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
            cotizacion_prefijo=self.campo_cotizacion_prefijo.text().strip() or "COT",
            orden_prefijo=self.campo_orden_prefijo.text().strip() or "OC",
            devolucion_prefijo=self.campo_devolucion_prefijo.text().strip() or "DEV",
            recibo_caja_prefijo=self.campo_recibo_prefijo.text().strip() or "RC",
            factura_resolucion=self.campo_resolucion.text().strip(),
            dian_modalidad=self.combo_dian_modalidad.currentData(),
            dian_tipo_defecto=self.combo_dian_tipo.currentText(),
            dian_prefijo=self.campo_dian_prefijo.text().strip() or "FE",
            dian_siguiente=self.campo_dian_siguiente.value(),
            dian_resolucion=self.campo_dian_resolucion.text().strip(),
            dian_rango_desde=self.campo_dian_rango_desde.value(),
            dian_rango_hasta=self.campo_dian_rango_hasta.value(),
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
            respaldo_automatico="si" if self.check_respaldo_auto.isChecked() else "no",
            respaldo_carpeta_externa=self.campo_respaldo_externo.text().strip(),
            dias_sin_movimiento_alerta=self.campo_dias_sin_mov.value(),
        )
        self.seguridad.registrar(self.usuario, "Cambio de configuracion", "CONFIGURACION",
                                 "Configuracion general actualizada")
        if self.al_guardar:
            self.al_guardar()
        aviso(self, "Configuracion guardada correctamente.")
