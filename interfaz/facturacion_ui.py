# -*- coding: utf-8 -*-
"""
Modulo de facturacion rapida: escanee el codigo de barras, escriba la cantidad y
el sistema calcula, descuenta inventario, guarda y permite imprimir.
"""
from __future__ import annotations

import os
import tempfile
from datetime import date, datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
                               QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QScrollArea, QSlider,
                               QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.buscador import BuscadorProductos
from interfaz.comunes import (Tabla, aviso, boton, campo, confirmar, error,
                              titulo_seccion)
from servicios import ErrorDatos, ErrorStock, fecha_legible


# ============================================================ EDITOR CLIENTE
class DialogoCliente(QDialog):
    """Registro rapido de clientes."""

    def __init__(self, terceros, cliente: dict = None, parent=None):
        super().__init__(parent)
        self.terceros = terceros
        self.cliente = cliente
        self.setWindowTitle("Editar cliente" if cliente else "Registrar cliente")
        self.setMinimumWidth(560)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(20, 18, 20, 18)
        caja.setSpacing(10)

        formulario = QGridLayout()
        formulario.setHorizontalSpacing(14)
        formulario.setVerticalSpacing(9)
        self.campo_nombre = QLineEdit()
        self.combo_tipo_id = QComboBox()
        self.combo_tipo_id.addItems(["CC", "NIT", "CE", "TI", "Pasaporte"])
        self.campo_identificacion = QLineEdit()
        self.campo_telefono = QLineEdit()
        self.campo_correo = QLineEdit()
        self.campo_direccion = QLineEdit()
        self.campo_ciudad = QLineEdit()
        self.combo_tipo = QComboBox()
        self.combo_tipo.addItems(["Cliente", "Empresa", "Credito", "Consumidor final"])
        self.campo_responsabilidades = QLineEdit()
        self.campo_responsabilidades.setPlaceholderText("Ej: R-99-PN, O-13")
        self.campo_cupo = QDoubleSpinBox()
        self.campo_cupo.setRange(0, 9_999_999_999)
        self.campo_cupo.setDecimals(2)
        self.combo_estado = QComboBox()
        self.combo_estado.addItems(["Activo", "Inactivo"])
        self.campo_notas = QLineEdit()

        campos = [
            ("Nombre o razon social *", self.campo_nombre, 0, 0, 2),
            ("Tipo de identificacion", self.combo_tipo_id, 1, 0),
            ("Numero identificacion / NIT", self.campo_identificacion, 1, 1),
            ("Telefono", self.campo_telefono, 2, 0),
            ("Correo electronico", self.campo_correo, 2, 1),
            ("Direccion", self.campo_direccion, 3, 0, 2),
            ("Ciudad", self.campo_ciudad, 4, 0),
            ("Tipo de cliente", self.combo_tipo, 4, 1),
            ("Resp. tributarias", self.campo_responsabilidades, 5, 0),
            ("Cupo de credito", self.campo_cupo, 5, 1),
            ("Estado", self.combo_estado, 6, 0),
            ("Notas", self.campo_notas, 6, 1),
        ]
        for etiqueta, widget, fila, columna, *resto in campos:
            extension = resto[0] if resto else 1
            formulario.addWidget(QLabel(etiqueta), fila, columna * 2)
            formulario.addWidget(widget, fila, columna * 2 + 1, 1, extension * 2 - 1)
        caja.addLayout(formulario)

        if cliente:
            self.campo_nombre.setText(cliente.get("nombre", ""))
            self.combo_tipo_id.setCurrentText(cliente.get("tipo_identificacion", "CC") or "CC")
            self.campo_identificacion.setText(cliente.get("identificacion", "") or "")
            self.campo_telefono.setText(cliente.get("telefono", "") or "")
            self.campo_correo.setText(cliente.get("correo", "") or "")
            self.campo_direccion.setText(cliente.get("direccion", "") or "")
            self.campo_ciudad.setText(cliente.get("ciudad", "") or "")
            self.combo_tipo.setCurrentText(cliente.get("tipo", "Cliente"))
            self.campo_responsabilidades.setText(cliente.get("responsabilidades", "") or "")
            self.campo_cupo.setValue(float(cliente.get("cupo_credito", 0) or 0))
            self.combo_estado.setCurrentText(cliente.get("estado", "Activo") or "Activo")
            self.campo_notas.setText(cliente.get("notas", "") or "")

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        guardar = boton("Guardar cliente", "exito")
        guardar.clicked.connect(self._guardar)
        pie.addWidget(cancelar)
        pie.addWidget(guardar)
        caja.addLayout(pie)
        QTimer.singleShot(40, self.campo_nombre.setFocus)

    def _guardar(self) -> None:
        datos = {
            "nombre": self.campo_nombre.text().strip(),
            "tipo_identificacion": self.combo_tipo_id.currentText(),
            "identificacion": self.campo_identificacion.text().strip(),
            "telefono": self.campo_telefono.text().strip(),
            "correo": self.campo_correo.text().strip(),
            "direccion": self.campo_direccion.text().strip(),
            "ciudad": self.campo_ciudad.text().strip(),
            "tipo": self.combo_tipo.currentText(),
            "responsabilidades": self.campo_responsabilidades.text().strip(),
            "cupo_credito": self.campo_cupo.value(),
            "estado": self.combo_estado.currentText(),
            "notas": self.campo_notas.text().strip(),
        }
        try:
            self.cliente_id = self.terceros.guardar_cliente(
                datos, self.cliente["id"] if self.cliente else None)
        except ErrorDatos as fallo:
            error(self, str(fallo))
            return
        self.accept()


# ======================================================== VISTA PREVIA PDF
class DialogoVistaPrevia(QDialog):
    """Vista previa de la factura antes de imprimir, con ajustes de impresion."""

    def __init__(self, factura: dict, parent=None):
        super().__init__(parent)
        self.factura = dict(factura)
        tipo_doc = "cotizacion" if self.factura.get("es_cotizacion") else "factura"
        self.setWindowTitle(f"Vista previa de la {tipo_doc} {factura.get('numero', '')}")
        self.resize(1080, 720)
        self.setStyleSheet(E.HOJA)
        self._construir()
        self._actualizar_vista()

    def _construir(self) -> None:
        principal = QHBoxLayout(self)
        principal.setContentsMargins(14, 12, 14, 12)
        principal.setSpacing(12)

        # Panel de configuracion
        panel = QFrame()
        panel.setObjectName("tarjeta")
        panel.setFixedWidth(320)
        caja = QVBoxLayout(panel)
        caja.setContentsMargins(14, 12, 14, 12)
        caja.setSpacing(9)
        caja.addWidget(titulo_seccion("Formato de impresion"))

        self.combo_formato = QComboBox()
        from impresion import ETIQUETAS_FORMATO
        for clave, etiqueta in ETIQUETAS_FORMATO.items():
            self.combo_formato.addItem(etiqueta, clave)
        self.combo_formato.addItem("Personalizado", "personalizado")
        indice = self.combo_formato.findData(CONFIG.get("formato_impresion", "carta"))
        self.combo_formato.setCurrentIndex(max(indice, 0))
        self.combo_formato.currentIndexChanged.connect(self._cambio_formato)
        caja.addWidget(campo("Tamano de papel", self.combo_formato))

        self.spin_ancho = QDoubleSpinBox()
        self.spin_ancho.setRange(40, 500)
        self.spin_ancho.setDecimals(1)
        self.spin_ancho.setSuffix(" mm")
        self.spin_ancho.setValue(CONFIG.flotante("ancho_papel", 216))
        self.spin_alto = QDoubleSpinBox()
        self.spin_alto.setRange(40, 1000)
        self.spin_alto.setDecimals(1)
        self.spin_alto.setSuffix(" mm")
        self.spin_alto.setValue(CONFIG.flotante("alto_papel", 279))
        personalizado = QHBoxLayout()
        personalizado.addWidget(self.spin_ancho)
        personalizado.addWidget(self.spin_alto)
        self.caja_personalizado = QWidget()
        caja_personalizado = QVBoxLayout(self.caja_personalizado)
        caja_personalizado.setContentsMargins(0, 0, 0, 0)
        caja_personalizado.addWidget(QLabel("Ancho y alto del documento"))
        caja_personalizado.addLayout(personalizado)
        caja.addWidget(self.caja_personalizado)

        self.combo_orientacion = QComboBox()
        self.combo_orientacion.addItem("Vertical", "vertical")
        self.combo_orientacion.addItem("Horizontal", "horizontal")
        indice = self.combo_orientacion.findData(CONFIG.get("orientacion", "vertical"))
        self.combo_orientacion.setCurrentIndex(max(indice, 0))
        caja.addWidget(campo("Orientacion", self.combo_orientacion))

        margenes = QGridLayout()
        self.spin_izq = self._spin_margen("margen_izq", 10)
        self.spin_der = self._spin_margen("margen_der", 10)
        self.spin_sup = self._spin_margen("margen_sup", 10)
        self.spin_inf = self._spin_margen("margen_inf", 10)
        margenes.addWidget(QLabel("Izquierdo"), 0, 0)
        margenes.addWidget(self.spin_izq, 0, 1)
        margenes.addWidget(QLabel("Derecho"), 1, 0)
        margenes.addWidget(self.spin_der, 1, 1)
        margenes.addWidget(QLabel("Superior"), 2, 0)
        margenes.addWidget(self.spin_sup, 2, 1)
        margenes.addWidget(QLabel("Inferior"), 3, 0)
        margenes.addWidget(self.spin_inf, 3, 1)
        caja.addWidget(titulo_seccion("Margenes"))
        caja.addLayout(margenes)

        caja.addWidget(titulo_seccion("Escala de impresion"))
        self.slider_escala = QSlider(Qt.Horizontal)
        self.slider_escala.setRange(50, 150)
        self.slider_escala.setValue(int(CONFIG.flotante("escala", 100)))
        self.etiqueta_escala = QLabel(f"{self.slider_escala.value()} %")
        self.slider_escala.valueChanged.connect(
            lambda v: self.etiqueta_escala.setText(f"{v} %"))
        fila_escala = QHBoxLayout()
        fila_escala.addWidget(self.slider_escala, 1)
        fila_escala.addWidget(self.etiqueta_escala)
        caja.addLayout(fila_escala)

        self.check_barras = QCheckBox("Incluir codigo de barras de la factura")
        self.check_barras.setChecked(CONFIG.booleano("mostrar_codigo_barras", True))
        caja.addWidget(self.check_barras)

        caja.addSpacing(6)
        actualizar = boton("Actualizar vista previa", "secundario")
        actualizar.clicked.connect(self._actualizar_vista)
        caja.addWidget(actualizar)

        imprimir = boton("Imprimir (abre el cuadro del sistema)", "exito")
        imprimir.setMinimumHeight(42)
        imprimir.clicked.connect(self._imprimir)
        caja.addWidget(imprimir)

        pdf = boton("Guardar como PDF", "aviso")
        pdf.clicked.connect(self._guardar_pdf)
        caja.addWidget(pdf)

        abrir = boton("Abrir PDF en el visor del sistema", "secundario")
        abrir.clicked.connect(self._abrir_pdf)
        caja.addWidget(abrir)

        guardar_config = boton("Guardar estos ajustes", "secundario")
        guardar_config.clicked.connect(self._guardar_configuracion)
        caja.addWidget(guardar_config)
        caja.addStretch()

        self.ruta_pdf = ""
        self.area = QLabel()
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setStyleSheet(
            f"background: {E.GRIS_FONDO}; border: 1px solid {E.GRIS_BORDE}; "
            "border-radius: 8px;")
        self.area.setWordWrap(True)

        self.contenedor = QScrollArea()
        self.contenedor.setWidgetResizable(True)
        self.contenedor.setWidget(self.area)
        self.contenedor.setStyleSheet("border: none;")

        principal.addWidget(panel)
        principal.addWidget(self.contenedor, 1)
        self._cambio_formato()

    @staticmethod
    def _spin_margen(clave: str, defecto: float):
        spin = QDoubleSpinBox()
        spin.setRange(0, 60)
        spin.setDecimals(1)
        spin.setSuffix(" mm")
        spin.setValue(CONFIG.flotante(clave, defecto))
        return spin

    def _cambio_formato(self) -> None:
        from impresion import es_tirilla
        personalizado = self.combo_formato.currentData() == "personalizado"
        self.caja_personalizado.setVisible(personalizado)
        tirilla = es_tirilla(self.combo_formato.currentData())
        self.combo_orientacion.setEnabled(not tirilla)

    def parametros(self) -> dict:
        return {
            "formato": self.combo_formato.currentData(),
            "escala": self.slider_escala.value(),
            "margenes": (self.spin_izq.value(), self.spin_der.value(),
                         self.spin_sup.value(), self.spin_inf.value()),
            "orientacion": self.combo_orientacion.currentData(),
            "incluir_barras": self.check_barras.isChecked(),
        }

    def _configuracion_actual(self) -> dict:
        ajustes = self.parametros()
        return {
            "formato_impresion": ajustes["formato"],
            "ancho_papel": self.spin_ancho.value(),
            "alto_papel": self.spin_alto.value(),
            "margen_izq": self.spin_izq.value(),
            "margen_der": self.spin_der.value(),
            "margen_sup": self.spin_sup.value(),
            "margen_inf": self.spin_inf.value(),
            "orientacion": ajustes["orientacion"],
            "escala": ajustes["escala"],
            "mostrar_codigo_barras": "si" if self.check_barras.isChecked() else "no",
        }

    def _actualizar_vista(self) -> None:
        from impresion import generar_cotizacion_pdf, generar_factura_pdf
        ajustes = self.parametros()
        carpeta = os.path.join(tempfile.gettempdir(), "sistema_facturacion")
        os.makedirs(carpeta, exist_ok=True)
        pref = "cotizacion" if self.factura.get("es_cotizacion") else "factura"
        self.ruta_pdf = os.path.join(carpeta, f"{pref}_{self.factura['numero']}.pdf")
        try:
            if self.factura.get("es_cotizacion"):
                generar_cotizacion_pdf(self.factura, self.ruta_pdf, **ajustes)
            else:
                generar_factura_pdf(self.factura, self.ruta_pdf, **ajustes)
        except Exception as fallo:  # noqa: BLE001
            self.area.setText(f"No se pudo generar la vista previa:\n{fallo}")
            return
        # Vista previa como texto del PDF generado (el PDF real se abre aparte)
        try:
            from pypdf import PdfReader
            lector = PdfReader(self.ruta_pdf)
            texto = lector.pages[0].extract_text() or ""
        except Exception:  # noqa: BLE001
            texto = ""
        paginas = self._contar_paginas()
        resumen = (
            f"Vista previa lista para {self.combo_formato.currentText()}\n"
            f"Paginas del documento: {paginas}\n"
            f"Escala: {self.slider_escala.value()} %\n\n"
            "Use 'Imprimir' para abrir el cuadro de impresion del sistema, "
            "donde puede elegir la impresora instalada (laser, inyeccion o "
            "tiquetera POS) y su configuracion de papel.\n\n"
            "------------------------------------------------------------------------\n\n")
        self.area.setText(resumen + texto)
        self.area.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def _contar_paginas(self) -> int:
        try:
            from pypdf import PdfReader
            return len(PdfReader(self.ruta_pdf).pages)
        except Exception:  # noqa: BLE001
            return 1

    def _guardar_configuracion(self) -> None:
        CONFIG.actualizar(**self._configuracion_actual())
        aviso(self, "Los ajustes de impresion quedaron guardados como predeterminados.")

    def _imprimir(self) -> None:
        if not self.ruta_pdf or not os.path.exists(self.ruta_pdf):
            self._actualizar_vista()
        if self._imprimir_sistema():
            return
        aviso(self,
              "Se abrio el documento con la aplicacion predeterminada del sistema.\n\n"
              "Desde alli use Ctrl+P para elegir la impresora instalada.")
        self._abrir_pdf()

    def _imprimir_sistema(self) -> bool:
        """Intenta imprimir con el cuadro de dialogo del sistema operativo."""
        if os.name == "nt":
            try:
                os.startfile(self.ruta_pdf, "print")  # noqa: S606
                return True
            except Exception:  # noqa: BLE001
                return False
        return False

    def _guardar_pdf(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        es_cot = bool(self.factura.get("es_cotizacion"))
        pref = "Cotizacion" if es_cot else "Factura"
        sugerido = os.path.join(
            os.path.expanduser("~"), f"{pref}_{self.factura['numero']}.pdf")
        ruta, _ = QFileDialog.getSaveFileName(self, f"Guardar {pref.lower()} en PDF", sugerido,
                                              "Documento PDF (*.pdf)")
        if not ruta:
            return
        from impresion import generar_cotizacion_pdf, generar_factura_pdf
        try:
            if es_cot:
                generar_cotizacion_pdf(self.factura, ruta, **self.parametros())
            else:
                generar_factura_pdf(self.factura, ruta, **self.parametros())
        except Exception as fallo:  # noqa: BLE001
            error(self, f"No se pudo guardar el PDF:\n{fallo}")
            return
        aviso(self, f"{pref} guardada en:\n{ruta}")

    def _abrir_pdf(self) -> None:
        if not self.ruta_pdf or not os.path.exists(self.ruta_pdf):
            return
        from interfaz.sistema import abrir_documento
        abrir_documento(self.ruta_pdf)


# ======================================================= PANEL DE FACTURACION
class PanelFacturacion(QWidget):
    """Punto de venta: escanee, cobre, guarde e imprima."""

    venta_guardada = Signal()

    def __init__(self, ventas, inventario, terceros, usuario: str, parent=None):
        super().__init__(parent)
        self.ventas = ventas
        self.inv = inventario
        self.terceros = terceros
        self.usuario = usuario
        self.lineas: list = []
        self.cliente = {"nombre": "Consumidor final", "identificacion": "", "telefono": "",
                        "direccion": "", "correo": "", "id": None}
        self._construir()
        self._cargar_numero()
        self._refrescar()

    # ------------------------------------------------------------ estructura
    def _construir(self) -> None:
        principal = QHBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(12)

        izquierda = QVBoxLayout()
        izquierda.setSpacing(10)

        # Escaner
        recuadro = QFrame()
        recuadro.setObjectName("franja")
        caja_scan = QVBoxLayout(recuadro)
        caja_scan.setContentsMargins(16, 12, 16, 12)
        fila_titulo = QHBoxLayout()
        etiqueta = QLabel("Escanee el codigo de barras del producto")
        etiqueta.setObjectName("seccionTitulo")
        self.etiqueta_numero = QLabel()
        self.etiqueta_numero.setStyleSheet(
            f"color: {E.ROJO}; font-size: 12pt; font-weight: 700;")
        fila_titulo.addWidget(etiqueta)
        fila_titulo.addStretch()
        fila_titulo.addWidget(self.etiqueta_numero)
        caja_scan.addLayout(fila_titulo)
        self.entrada = QLineEdit()
        self.entrada.setObjectName("escanerFactura")
        self.entrada.setPlaceholderText("Codigo de barras  →  Enter")
        self.entrada.returnPressed.connect(self._escanear)
        caja_scan.addWidget(self.entrada)

        # Buscador inteligente: se abre debajo del campo mientras se escribe
        self.buscador = BuscadorProductos(self.window(), self.inv)
        self.buscador.elegido.connect(self._producto_elegido)
        self.buscador.instalar_en(self.entrada, minimo=1)

        self.mensaje = QLabel(
            "Escanee el codigo, o escriba el nombre o parte de el: aparece la lista de "
            "coincidencias debajo del campo.")
        self.mensaje.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        caja_scan.addWidget(self.mensaje)
        izquierda.addWidget(recuadro)

        # Detalle
        izquierda.addWidget(titulo_seccion("Productos de la factura"))
        self.tabla = Tabla(["Codigo", "Descripcion", "Cantidad", "Valor unitario",
                            "Desc. %", "Impuesto", "Valor total"])
        self.tabla.cellDoubleClicked.connect(self._editar_linea)
        izquierda.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        for texto, funcion, tipo in (
                ("Editar cantidad / descuento (F3)", lambda: self._editar_linea(
                    self.tabla.currentRow(), 0), "secundario"),
                ("Quitar producto (Supr)", self._quitar_linea, "secundario"),
                ("Vaciar factura (F4)", self._vaciar, "secundario"),
                ("Buscar producto (F6)", self._buscar_producto, "secundario")):
            boton_accion = boton(texto, tipo)
            boton_accion.clicked.connect(funcion)
            acciones.addWidget(boton_accion)
        acciones.addStretch()
        izquierda.addLayout(acciones)
        principal.addLayout(izquierda, 3)

        # Columna derecha: cliente, totales y pago
        derecha = QVBoxLayout()
        derecha.setSpacing(10)

        caja_cliente = QFrame()
        caja_cliente.setObjectName("tarjeta")
        caja_cliente.setContentsMargins(0, 0, 0, 0)
        caja_c = QVBoxLayout(caja_cliente)
        caja_c.setContentsMargins(14, 12, 14, 12)
        caja_c.setSpacing(7)
        caja_c.addWidget(titulo_seccion("Cliente"))
        self.combo_cliente = QComboBox()
        self.combo_cliente.setEditable(True)
        self.combo_cliente.lineEdit().setPlaceholderText("Seleccione o escriba el cliente")
        self.combo_cliente.currentIndexChanged.connect(self._cambio_cliente)
        caja_c.addWidget(self.combo_cliente)
        fila_cliente = QHBoxLayout()
        nuevo_cliente = boton("Cliente nuevo (F7)", "secundario")
        nuevo_cliente.clicked.connect(self._nuevo_cliente)
        fila_cliente.addWidget(nuevo_cliente)
        caja_c.addLayout(fila_cliente)
        self.etiqueta_cliente = QLabel()
        self.etiqueta_cliente.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 8.5pt;")
        self.etiqueta_cliente.setWordWrap(True)
        caja_c.addWidget(self.etiqueta_cliente)
        derecha.addWidget(caja_cliente)

        caja_totales = QFrame()
        caja_totales.setObjectName("tarjeta")
        caja_t = QVBoxLayout(caja_totales)
        caja_t.setContentsMargins(14, 12, 14, 12)
        caja_t.setSpacing(7)
        caja_t.addWidget(titulo_seccion("Resumen"))

        self.etiqueta_subtotal = QLabel()
        self.etiqueta_descuento = QLabel()
        self.etiqueta_impuesto = QLabel()
        for etiqueta in (self.etiqueta_subtotal, self.etiqueta_descuento,
                         self.etiqueta_impuesto):
            etiqueta.setStyleSheet("font-size: 10pt;")
            caja_t.addWidget(etiqueta)

        fila_descuento = QHBoxLayout()
        fila_descuento.addWidget(QLabel("Descuento global (%)"))
        self.spin_descuento = QDoubleSpinBox()
        self.spin_descuento.setRange(0, CONFIG.flotante("descuento_maximo", 100.0))
        self.spin_descuento.setDecimals(2)
        self.spin_descuento.valueChanged.connect(self._refrescar)
        fila_descuento.addWidget(self.spin_descuento)
        caja_t.addLayout(fila_descuento)

        caja_t.addWidget(QLabel("TOTAL A PAGAR"))
        self.etiqueta_total = QLineEdit()
        self.etiqueta_total.setObjectName("totalGrande")
        self.etiqueta_total.setReadOnly(True)
        self.etiqueta_total.setAlignment(Qt.AlignRight)
        caja_t.addWidget(self.etiqueta_total)
        self.etiqueta_unidades = QLabel()
        self.etiqueta_unidades.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 8.5pt;")
        caja_t.addWidget(self.etiqueta_unidades)
        derecha.addWidget(caja_totales)

        caja_pago = QFrame()
        caja_pago.setObjectName("tarjeta")
        caja_p = QVBoxLayout(caja_pago)
        caja_p.setContentsMargins(14, 12, 14, 12)
        caja_p.setSpacing(7)
        caja_p.addWidget(titulo_seccion("Pago"))
        self.combo_pago = QComboBox()
        medios = list(CONFIG.get("medios_pago", ["Efectivo", "Transferencia", "Nequi",
                                                "Daviplata", "Tarjeta", "Credito", "Otros"]))
        if "Pago mixto" not in medios:
            medios.append("Pago mixto")
        self.combo_pago.addItems(medios)
        self.combo_pago.currentIndexChanged.connect(self._cambio_pago)
        caja_p.addWidget(campo("Forma de pago", self.combo_pago))

        self.campo_recibido = QDoubleSpinBox()
        self.campo_recibido.setRange(0, 9_999_999_999)
        self.campo_recibido.setDecimals(2)
        self.campo_recibido.setGroupSeparatorShown(True)
        self.campo_recibido.valueChanged.connect(self._calcular_cambio)
        self.etiqueta_cambio = QLabel()
        self.etiqueta_cambio.setStyleSheet(
            f"font-size: 11pt; font-weight: 700; color: {E.VERDE};")
        caja_p.addWidget(campo("Efectivo recibido", self.campo_recibido))
        caja_p.addWidget(self.etiqueta_cambio)

        self.campo_observaciones = QLineEdit()
        self.campo_observaciones.setPlaceholderText("Observaciones de la factura")
        caja_p.addWidget(campo("Observaciones", self.campo_observaciones))
        derecha.addWidget(caja_pago)

        botones = QHBoxLayout()
        cobrar = boton("COBRAR Y GUARDAR  (F12)", "exito")
        cobrar.setMinimumHeight(46)
        cobrar.clicked.connect(self._cobrar)
        botones.addWidget(cobrar)
        derecha.addLayout(botones)

        segunda = QHBoxLayout()
        imprimir = boton("Imprimir ultima factura (F8)", "secundario")
        imprimir.clicked.connect(self._imprimir_ultima)
        segunda.addWidget(imprimir)
        derecha.addLayout(segunda)

        pendiente = boton("Agregar linea sin codigo (F9)", "secundario")
        pendiente.clicked.connect(self._buscar_producto)
        derecha.addWidget(pendiente)
        derecha.addStretch()

        principal.addLayout(derecha, 2)

        # Atajos de teclado
        QShortcut(QKeySequence("F3"), self, activated=lambda: self._editar_linea(
            self.tabla.currentRow(), 0))
        QShortcut(QKeySequence("F4"), self, activated=self._vaciar)
        QShortcut(QKeySequence("F6"), self, activated=self._buscar_producto)
        QShortcut(QKeySequence("F7"), self, activated=self._nuevo_cliente)
        QShortcut(QKeySequence("F8"), self, activated=self._imprimir_ultima)
        QShortcut(QKeySequence("F9"), self, activated=self._buscar_producto)
        QShortcut(QKeySequence("F12"), self, activated=self._cobrar)
        QShortcut(QKeySequence("Delete"), self.tabla, activated=self._quitar_linea)
        QTimer.singleShot(80, self.entrada.setFocus)

        self.ultima_factura = None

    # ------------------------------------------------------------- catalogos
    def _cargar_numero(self) -> None:
        self.etiqueta_numero.setText(f"Factura No. {self.ventas.numero_siguiente()}")

    def recargar_clientes(self) -> None:
        clientes = self.terceros.listar_clientes()
        self.combo_cliente.blockSignals(True)
        self.combo_cliente.clear()
        for cliente in clientes:
            etiqueta = cliente["nombre"]
            if cliente["identificacion"]:
                etiqueta += f"  ·  {cliente['identificacion']}"
            self.combo_cliente.addItem(etiqueta, cliente)
        self.combo_cliente.setCurrentIndex(0)
        self.combo_cliente.blockSignals(False)
        self._cambio_cliente(0)

    # -------------------------------------------------------------- escaneo
    def _escanear(self) -> None:
        codigo = self.entrada.text().strip()
        self.entrada.clear()
        if not codigo:
            return
        if not codigo:
            return
        producto = self.inv.buscar_por_codigo(codigo)
        if not producto:
            # Puede ser que haya escrito parte del nombre: se ofrece la lista
            self.buscador.buscar(codigo)
            self._avisar(f"'{codigo}' no es un codigo registrado. "
                         "Elija el producto en la lista de coincidencias.", E.AMBAR)
            return
        self.buscador.ocultar()
        self._agregar(producto)

    def _producto_elegido(self, producto: dict) -> None:
        """Agrega el producto que el usuario escogio en el buscador."""
        self.entrada.clear()
        self._agregar(producto)

    def _agregar(self, producto: dict) -> None:
        """Agrega una unidad del producto a la factura."""
        if float(producto["stock"]) <= 0:
            self._avisar(f"'{producto['nombre']}' no tiene existencias disponibles.",
                         E.ROJO)
            return
        existente = next((l for l in self.lineas
                          if l["producto_id"] == producto["id"]), None)
        if existente:
            if existente["cantidad"] + 1 > float(producto["stock"]):
                self._avisar(
                    f"No hay mas existencias de '{producto['nombre']}' (disponible "
                    f"{CONFIG.formatear_numero(producto['stock'], 2)}).", E.ROJO)
                return
            existente["cantidad"] += 1
            self._recalcular_linea(existente)
            self._avisar(f"{producto['nombre']}  ->  cantidad "
                         f"{CONFIG.formatear_numero(existente['cantidad'], 2)}", E.VERDE)
        else:
            linea = self.ventas.calcular_linea(producto, 1)
            linea["stock"] = float(producto["stock"])
            self.lineas.append(linea)
            self._avisar(f"{producto['nombre']}  ·  "
                         f"{CONFIG.formatear_moneda(producto['precio_venta'])}", E.VERDE)
        self._refrescar()

    def _recalcular_linea(self, linea: dict) -> None:
        producto = self.inv.obtener(linea["producto_id"])
        if not producto:
            return
        nueva = self.ventas.calcular_linea(producto, linea["cantidad"],
                                          linea.get("descuento_pct", 0))
        nueva["stock"] = float(producto["stock"])
        linea.clear()
        linea.update(nueva)

    def _recalcular_todo(self) -> None:
        for linea in self.lineas:
            self._recalcular_linea(linea)

    def _editar_linea(self, fila: int, columna: int) -> None:
        if fila < 0 or fila >= len(self.lineas):
            aviso(self, "Seleccione la linea que desea modificar.")
            return
        linea = self.lineas[fila]
        dialogo = DialogoLineaFactura(linea, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            cantidad, descuento = dialogo.valores()
            if cantidad > linea["stock"] and not CONFIG.booleano("permitir_stock_negativo"):
                error(self, f"Existencias insuficientes. Disponible: "
                            f"{CONFIG.formatear_numero(linea['stock'], 2)}")
                return
            linea["cantidad"] = cantidad
            linea["descuento_pct"] = descuento
            self._recalcular_linea(linea)
            self._refrescar()

    def _quitar_linea(self) -> None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self.lineas):
            return
        self.lineas.pop(fila)
        self._refrescar()

    def _vaciar(self) -> None:
        if not self.lineas:
            return
        if confirmar(self, "Desea vaciar todos los productos de la factura?"):
            self.lineas.clear()
            self.spin_descuento.setValue(0)
            self.buscador.ocultar()
            self._refrescar()

    def _buscar_producto(self) -> None:
        dialogo = DialogoBuscarProducto(self.inv, parent=self, sin_codigo=True)
        if dialogo.exec() == QDialog.Accepted and dialogo.seleccionado:
            producto = dialogo.seleccionado
            self.entrada.setText(producto["codigo_barras"])
            self._escanear()

    def _nuevo_cliente(self) -> None:
        dialogo = DialogoCliente(self.terceros, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.recargar_clientes()
            indice = self.combo_cliente.findData(
                self.terceros.obtener_cliente(dialogo.cliente_id))
            if indice >= 0:
                self.combo_cliente.setCurrentIndex(indice)

    def _cambio_cliente(self, indice: int) -> None:
        datos = self.combo_cliente.currentData()
        if isinstance(datos, dict):
            self.cliente = datos
        else:
            texto = self.combo_cliente.currentText().strip()
            self.cliente = {"nombre": texto or "Consumidor final", "identificacion": "",
                            "telefono": "", "direccion": "", "correo": "", "id": None}
        detalle = []
        if self.cliente.get("identificacion"):
            detalle.append(f"Identificacion: {self.cliente['identificacion']}")
        if self.cliente.get("telefono"):
            detalle.append(f"Telefono: {self.cliente['telefono']}")
        if self.cliente.get("direccion"):
            detalle.append(f"Direccion: {self.cliente['direccion']}")
        if self.cliente.get("correo"):
            detalle.append(f"Correo: {self.cliente['correo']}")
        self.etiqueta_cliente.setText("  ·  ".join(detalle) or
                                      "Consumidor final sin datos adicionales")

    def _cambio_pago(self) -> None:
        credito = self.combo_pago.currentText() == "Credito"
        self.campo_recibido.setEnabled(not credito)
        if credito:
            self.campo_recibido.setValue(0)

    def _calcular_cambio(self) -> None:
        recibido = self.campo_recibido.value()
        total = self.totales["total"] if hasattr(self, "totales") else 0
        if recibido <= 0:
            self.etiqueta_cambio.setText("")
            return
        diferencia = recibido - total
        if diferencia >= 0:
            self.etiqueta_cambio.setStyleSheet(
                f"font-size: 11pt; font-weight: 700; color: {E.VERDE};")
            self.etiqueta_cambio.setText(
                f"Cambio: {CONFIG.formatear_moneda(diferencia)}")
        else:
            self.etiqueta_cambio.setStyleSheet(
                f"font-size: 11pt; font-weight: 700; color: {E.ROJO};")
            self.etiqueta_cambio.setText(
                f"Falta: {CONFIG.formatear_moneda(-diferencia)}")

    def _avisar(self, texto: str, color: str = None) -> None:
        self.mensaje.setText(texto)
        self.mensaje.setStyleSheet(
            f"color: {color or E.TEXTO_SUAVE}; font-size: 9.5pt; font-weight: 600;")

    # -------------------------------------------------------------- refrescos
    def _refrescar(self) -> None:
        filas = []
        for linea in self.lineas:
            filas.append([
                linea["codigo_barras"], linea["descripcion"], linea["cantidad"],
                linea["precio_unitario"], linea["descuento_pct"],
                linea["impuesto_tarifa"], linea["total"],
            ])
        self.tabla.cargar(filas, formato={2: "numero", 3: "moneda", 4: "numero",
                                          5: "numero", 6: "moneda"})
        self.totales = self.ventas.totalizar(self.lineas, self.spin_descuento.value())
        self.etiqueta_subtotal.setText(
            f"Subtotal:  {CONFIG.formatear_moneda(self.totales['subtotal'])}")
        self.etiqueta_descuento.setText(
            f"Descuentos:  - {CONFIG.formatear_moneda(self.totales['descuento_valor'])}")
        self.etiqueta_impuesto.setText(
            f"{CONFIG.get('impuesto_nombre', 'IVA')} "
            f"({CONFIG.formatear_numero(self.totales['impuesto_tarifa'], 2)} %):  "
            f"{CONFIG.formatear_moneda(self.totales['impuesto_valor'])}")
        self.etiqueta_total.setText(CONFIG.formatear_moneda(self.totales["total"]))
        self.etiqueta_unidades.setText(
            f"{len(self.lineas)} productos  ·  "
            f"{CONFIG.formatear_numero(self.totales['unidades'], 2)} unidades  ·  "
            f"Utilidad estimada {CONFIG.formatear_moneda(self.totales['utilidad'])}")
        self._calcular_cambio()
        self.etiqueta_numero.setText(f"Factura No. {self.ventas.numero_siguiente()}")

    # ----------------------------------------------------------------- cobro
    def _cobrar(self) -> None:
        if not self.lineas:
            aviso(self, "Escanee al menos un producto antes de cobrar.")
            self.entrada.setFocus()
            return
        if CONFIG.booleano("pedir_cliente") and not self.cliente.get("nombre"):
            aviso(self, "El sistema esta configurado para exigir cliente en la factura.")
            return
        total = self.totales["total"]
        forma = self.combo_pago.currentText()
        pagos_mixtos = None
        if forma == "Pago mixto":
            dlg_mix = DialogoPagoMixto(total, parent=self)
            if dlg_mix.exec() != QDialog.Accepted:
                return
            pagos_mixtos = dlg_mix.pagos
        if (forma == "Credito" or (pagos_mixtos and any(
                p["medio_pago"].lower() in ("credito", "crédito") for p in pagos_mixtos))) \
                and not self.cliente.get("id"):
            if not confirmar(self, "Las ventas a credito deben tener un cliente "
                                   "registrado. Desea continuar como consumidor final?"):
                return
        if not confirmar(self, f"Confirmar la venta por "
                               f"{CONFIG.formatear_moneda(total)}?\n\n"
                               "Se descontara del inventario y se guardara la factura."):
            return
        datos = {
            "cliente_id": self.cliente.get("id"),
            "cliente_nombre": self.cliente.get("nombre") or "Consumidor final",
            "cliente_doc": self.cliente.get("identificacion", ""),
            "cliente_tel": self.cliente.get("telefono", ""),
            "cliente_dir": self.cliente.get("direccion", ""),
            "cliente_correo": self.cliente.get("correo", ""),
            "descuento_pct": self.spin_descuento.value(),
            "forma_pago": forma,
            "pagos": pagos_mixtos,
            "estado": "Credito" if forma == "Credito" else "Pagada",
            "observaciones": self.campo_observaciones.text().strip(),
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            resultado = self.ventas.guardar_factura(datos, self.lineas, self.usuario)
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        except Exception as fallo:  # noqa: BLE001
            error(self, f"No se pudo guardar la factura:\n{fallo}")
            return

        self.ultima_factura = self.ventas.obtener_factura(resultado["id"])
        self.venta_guardada.emit()
        # Imprime si la configuracion lo pide
        if CONFIG.booleano("imprimir_automatico", False):
            DialogoVistaPrevia(self.ultima_factura, parent=self).exec()
        else:
            respuesta = QMessageBox.question(
                self, "Venta registrada",
                f"Factura {resultado['numero']} guardada por "
                f"{CONFIG.formatear_moneda(resultado['total'])}.\n\n"
                "Desea ver la vista previa e imprimirla ahora?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if respuesta == QMessageBox.Yes:
                DialogoVistaPrevia(self.ultima_factura, parent=self).exec()
        self.lineas.clear()
        self.spin_descuento.setValue(0)
        self.campo_observaciones.clear()
        self.campo_recibido.setValue(0)
        self._cargar_numero()
        self._refrescar()
        self.entrada.setFocus()

    def _imprimir_ultima(self) -> None:
        if not self.ultima_factura:
            ultimas = self.ventas.listar(limite=1)
            if not ultimas:
                aviso(self, "Todavia no se ha generado ninguna factura.")
                return
            self.ultima_factura = self.ventas.obtener_factura(ultimas[0]["id"])
        DialogoVistaPrevia(self.ultima_factura, parent=self).exec()


class DialogoPagoMixto(QDialog):
    """Distribucion del pago en multiples medios (efectivo, Nequi, Daviplata, tarjeta, etc.)."""

    def __init__(self, total: float, parent=None):
        super().__init__(parent)
        self.total = float(total)
        self.pagos: list = []
        self.setWindowTitle("Registrar pago mixto")
        self.setMinimumWidth(460)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(18, 16, 18, 16)
        caja.setSpacing(10)

        lbl_tot = QLabel(f"Total a cubrir: {CONFIG.formatear_moneda(self.total)}")
        lbl_tot.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(lbl_tot)

        medios = [m for m in CONFIG.get(
            "medios_pago", ["Efectivo", "Transferencia", "Nequi", "Daviplata", "Tarjeta", "Credito", "Otros"]
        ) if m != "Pago mixto"]
        form = QFormLayout()
        self.controles = []
        for idx, medio in enumerate(medios):
            sp = QDoubleSpinBox()
            sp.setRange(0, 9_999_999_999)
            sp.setDecimals(2)
            sp.setGroupSeparatorShown(True)
            if idx == 0:
                sp.setValue(self.total)
            sp.valueChanged.connect(self._actualizar)
            form.addRow(medio, sp)
            self.controles.append((medio, sp))
        caja.addLayout(form)

        self.lbl_estado = QLabel()
        self.lbl_estado.setStyleSheet("font-weight: 700;")
        caja.addWidget(self.lbl_estado)

        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(self.reject)
        ok = boton("Confirmar pagos", "exito")
        ok.clicked.connect(self._confirmar)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        self._actualizar()

    def _actualizar(self) -> None:
        suma = sum(sp.value() for _, sp in self.controles)
        dif = self.total - suma
        if abs(dif) < 0.05:
            self.lbl_estado.setStyleSheet(f"color: {E.VERDE}; font-weight: 700;")
            self.lbl_estado.setText("Pago cuadrado correctamente.")
        elif dif > 0:
            self.lbl_estado.setStyleSheet(f"color: {E.AMBAR}; font-weight: 700;")
            self.lbl_estado.setText(f"Falta por asignar: {CONFIG.formatear_moneda(dif)}")
        else:
            self.lbl_estado.setStyleSheet(f"color: {E.ROJO}; font-weight: 700;")
            self.lbl_estado.setText(f"Excede el total en: {CONFIG.formatear_moneda(-dif)}")

    def _confirmar(self) -> None:
        suma = sum(sp.value() for _, sp in self.controles)
        if abs(self.total - suma) > 0.05:
            error(self, "La suma de los medios de pago debe coincidir exactamente con el total.")
            return
        self.pagos = [{"medio_pago": m, "valor": sp.value()}
                      for m, sp in self.controles if sp.value() > 0]
        self.accept()


class DialogoLineaFactura(QDialog):
    """Cantidad y descuento de una linea de la factura."""

    def __init__(self, linea: dict, parent=None):
        super().__init__(parent)
        self.linea = linea
        self.setWindowTitle("Cantidad y descuento")
        self.setStyleSheet(E.HOJA)
        self.setMinimumWidth(440)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(20, 18, 20, 18)
        caja.setSpacing(10)

        nombre = QLabel(linea["descripcion"])
        nombre.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {E.AZUL};")
        nombre.setWordWrap(True)
        caja.addWidget(nombre)
        detalle = QLabel(f"Valor unitario: "
                         f"{CONFIG.formatear_moneda(linea['precio_unitario'])}  ·  "
                         f"Existencia: {CONFIG.formatear_numero(linea.get('stock', 0), 2)}")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        caja.addWidget(detalle)
        caja.addSpacing(6)

        self.cantidad = QDoubleSpinBox()
        self.cantidad.setRange(0.01, 999999)
        self.cantidad.setDecimals(2)
        self.cantidad.setValue(float(linea["cantidad"]))
        self.cantidad.selectAll()
        self.descuento = QDoubleSpinBox()
        self.descuento.setRange(0, CONFIG.flotante("descuento_maximo", 100))
        self.descuento.setDecimals(2)
        self.descuento.setSuffix(" %")
        self.descuento.setValue(float(linea.get("descuento_pct", 0) or 0))

        formulario = QFormLayout()
        formulario.addRow("Cantidad", self.cantidad)
        formulario.addRow("Descuento", self.descuento)
        caja.addLayout(formulario)

        auto = QHBoxLayout()
        for cantidad in (1, 2, 3, 5, 10):
            boton_cantidad = boton(f"{cantidad}", "secundario")
            boton_cantidad.setMaximumWidth(56)
            boton_cantidad.clicked.connect(
                lambda _=False, c=cantidad: self.cantidad.setValue(c))
            auto.addWidget(boton_cantidad)
        auto.addStretch()
        caja.addLayout(auto)

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        aceptar = boton("Aplicar")
        aceptar.clicked.connect(self.accept)
        pie.addWidget(cancelar)
        pie.addWidget(aceptar)
        caja.addLayout(pie)
        self.cantidad.returnPressed.connect(self.accept)
        QTimer.singleShot(40, self.cantidad.setFocus)

    def valores(self) -> tuple:
        return self.cantidad.value(), self.descuento.value()


class DialogoBuscarProducto(QDialog):
    """Busqueda de productos cuando no se tiene el codigo a mano."""

    def __init__(self, inventario, parent=None, sin_codigo: bool = False):
        super().__init__(parent)
        self.inv = inventario
        self.seleccionado = None
        self.setWindowTitle("Buscar producto")
        self.resize(860, 560)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 14, 16, 14)
        caja.setSpacing(10)

        if sin_codigo:
            aviso_texto = QLabel(
                "El ingreso normal es por codigo de barras. Use esta busqueda solo "
                "cuando el producto no tenga etiqueta legible.")
            aviso_texto.setStyleSheet(f"color: {E.AMBAR}; font-size: 9pt;")
            aviso_texto.setWordWrap(True)
            caja.addWidget(aviso_texto)

        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Nombre, codigo de barras, marca o referencia...")
        self.busqueda.textChanged.connect(self._buscar)
        caja.addWidget(self.busqueda)

        self.tabla = Tabla(["Codigo", "Producto", "Marca", "Existencia", "Precio"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.accept())
        caja.addWidget(self.tabla)

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        aceptar = boton("Agregar a la factura")
        aceptar.clicked.connect(self.accept)
        pie.addWidget(cancelar)
        pie.addWidget(aceptar)
        caja.addLayout(pie)

        self.busqueda.returnPressed.connect(self._primero)
        self._buscar()
        QTimer.singleShot(40, self.busqueda.setFocus)

    def _buscar(self) -> None:
        productos = self.inv.listar(filtro=self.busqueda.text().strip())
        self._ids = [p["id"] for p in productos]
        filas = [[p["codigo_barras"], p["nombre"], p["marca"], p["stock"],
                  p["precio_venta"]] for p in productos]
        self.tabla.cargar(filas, formato={3: "numero", 4: "moneda"})
        if filas:
            self.tabla.seleccionar_fila(0)

    def _primero(self) -> None:
        if self.tabla.rowCount():
            self.tabla.seleccionar_fila(0)
            self.accept()

    def accept(self) -> None:
        fila = self.tabla.currentRow()
        if 0 <= fila < len(self._ids):
            self.seleccionado = self.inv.obtener(self._ids[fila])
        super().accept()
