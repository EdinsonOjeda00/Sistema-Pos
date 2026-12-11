# -*- coding: utf-8 -*-
"""
Modulo de inventario: catalogo, entrada de mercancia por codigo de barras,
alertas de existencias y consulta del historial de movimientos.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QSpinBox, QSplitter, QTabWidget, QVBoxLayout,
                               QWidget)
from PySide6.QtWidgets import QTableWidgetItem

from config import CONFIG
from interfaz import estilo as E
from interfaz.buscador import BuscadorProductos
from interfaz.comunes import (Tabla, aviso, boton, campo, confirmar, error, limpiar_layout,
                              titulo_seccion)
from servicios import ErrorDatos, ErrorStock, fecha_legible


# =========================================================== EDITOR PRODUCTO
class DialogoProducto(QDialog):
    """Alta y edicion de productos. El codigo de barras se puede escanear."""

    def __init__(self, inventario, categorias: list, proveedores: list,
                 producto: dict = None, codigo_inicial: str = "", usuario: str = "",
                 parent=None):
        super().__init__(parent)
        self.inv = inventario
        self.producto = producto
        self.usuario = usuario
        self.setWindowTitle("Editar producto" if producto else "Registrar producto nuevo")
        self.setMinimumWidth(720)
        self.setStyleSheet(E.HOJA)
        self._construir(categorias, proveedores, codigo_inicial)

    def _construir(self, categorias, proveedores, codigo_inicial) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(20, 18, 20, 18)
        principal.setSpacing(10)

        recuadro = QGroupBox("Codigo de barras")
        caja_codigo = QVBoxLayout(recuadro)
        self.campo_barras = QLineEdit()
        self.campo_barras.setObjectName("escaner")
        self.campo_barras.setPlaceholderText("Escanee el codigo o escribalo y pulse Enter")
        self.campo_barras.setText(codigo_inicial or (self.producto or {}).get("codigo_barras", ""))
        self.campo_barras.returnPressed.connect(self._verificar_codigo)
        caja_codigo.addWidget(self.campo_barras)
        self.aviso_codigo = QLabel(
            "Escanee con el lector USB: el sistema captura el codigo automaticamente.")
        self.aviso_codigo.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        caja_codigo.addWidget(self.aviso_codigo)
        principal.addWidget(recuadro)

        datos = QGroupBox("Informacion del producto")
        formulario = QGridLayout(datos)
        formulario.setHorizontalSpacing(14)
        formulario.setVerticalSpacing(9)

        self.campo_nombre = QLineEdit()
        self.campo_codigo_interno = QLineEdit()
        self.campo_descripcion = QLineEdit()
        self.campo_categoria = QComboBox()
        self.campo_categoria.setEditable(True)
        self.campo_categoria.addItems(categorias or ["General"])
        self.campo_marca = QLineEdit()
        self.campo_referencia = QLineEdit()
        self.campo_unidad = QComboBox()
        self.campo_unidad.addItems(["Unidad", "Caja", "Metro", "Kilo", "Litro", "Par",
                                    "Rollo", "Servicio"])
        self.campo_costo = QDoubleSpinBox()
        self.campo_costo.setRange(0, 9_999_999_999)
        self.campo_costo.setDecimals(2)
        self.campo_costo.setGroupSeparatorShown(True)
        self.campo_precio = QDoubleSpinBox()
        self.campo_precio.setRange(0, 9_999_999_999)
        self.campo_precio.setDecimals(2)
        self.campo_precio.setGroupSeparatorShown(True)
        self.campo_impuesto = QDoubleSpinBox()
        self.campo_impuesto.setRange(0, 100)
        self.campo_impuesto.setDecimals(2)
        self.campo_impuesto.setValue(CONFIG.tarifa_impuesto)
        self.campo_minimo = QDoubleSpinBox()
        self.campo_minimo.setRange(0, 999999)
        self.campo_minimo.setDecimals(2)
        self.campo_minimo.setValue(CONFIG.entero("stock_minimo_defecto", 5))
        self.campo_maximo = QDoubleSpinBox()
        self.campo_maximo.setRange(0, 999999)
        self.campo_maximo.setDecimals(2)
        self.campo_stock = QDoubleSpinBox()
        self.campo_stock.setRange(-999999, 999999)
        self.campo_stock.setDecimals(2)
        self.campo_ubicacion = QLineEdit()
        self.campo_proveedor = QComboBox()
        self.campo_proveedor.addItem("Sin proveedor asignado", None)
        for proveedor in proveedores:
            self.campo_proveedor.addItem(proveedor["nombre"], proveedor["id"])
        self.check_activo = QCheckBox("Producto activo")
        self.check_activo.setChecked(True)

        campos = [
            ("Nombre del producto *", self.campo_nombre, 0, 0, 1, 2),
            ("Codigo interno", self.campo_codigo_interno, 0, 2),
            ("Descripcion", self.campo_descripcion, 1, 0, 1, 3),
            ("Categoria", self.campo_categoria, 2, 0),
            ("Marca", self.campo_marca, 2, 1),
            ("Referencia", self.campo_referencia, 2, 2),
            ("Unidad de medida", self.campo_unidad, 3, 0),
            ("Costo de compra", self.campo_costo, 3, 1),
            ("Precio de venta *", self.campo_precio, 3, 2),
            ("Impuesto (%)", self.campo_impuesto, 4, 0),
            ("Existencia minima", self.campo_minimo, 4, 1),
            ("Existencia maxima", self.campo_maximo, 4, 2),
            ("Ubicacion en bodega", self.campo_ubicacion, 5, 0),
            ("Proveedor habitual", self.campo_proveedor, 5, 1),
            ("Existencia inicial", self.campo_stock, 5, 2),
        ]
        for etiqueta, widget, fila, columna, *resto in campos:
            columnas = resto[0] if resto else 1
            formulario.addWidget(QLabel(etiqueta), fila, columna * 2)
            formulario.addWidget(widget, fila, columna * 2 + 1, 1, columnas * 2 - 1)
        formulario.addWidget(self.check_activo, 6, 0, 1, 2)
        principal.addWidget(datos)

        self.etiqueta_margen = QLabel()
        self.etiqueta_margen.setStyleSheet(f"color: {E.VERDE}; font-weight: 700;")
        principal.addWidget(self.etiqueta_margen)
        self.campo_costo.valueChanged.connect(self._calcular_margen)
        self.campo_precio.valueChanged.connect(self._calcular_margen)
        self.campo_stock.valueChanged.connect(self._calcular_margen)
        self.campo_costo.setValue(0)
        self.campo_precio.setValue(0)

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        guardar = boton("Guardar producto", "exito")
        guardar.clicked.connect(self._guardar)
        pie.addWidget(cancelar)
        pie.addWidget(guardar)
        principal.addLayout(pie)

        if self.producto:
            self._cargar(self.producto)
            self.campo_stock.setEnabled(False)
            self.campo_stock.setToolTip(
                "La existencia se modifica con entradas de mercancia o ajustes de inventario.")
        self._calcular_margen()
        QTimer.singleShot(50, self.campo_nombre.setFocus)

    def _cargar(self, producto: dict) -> None:
        self.campo_nombre.setText(producto.get("nombre", ""))
        self.campo_codigo_interno.setText(producto.get("codigo_interno", "") or "")
        self.campo_descripcion.setText(producto.get("descripcion", ""))
        indice = self.campo_categoria.findText(producto.get("categoria", ""))
        if indice >= 0:
            self.campo_categoria.setCurrentIndex(indice)
        else:
            self.campo_categoria.setEditText(producto.get("categoria", "General"))
        self.campo_marca.setText(producto.get("marca", ""))
        self.campo_referencia.setText(producto.get("referencia", ""))
        self.campo_unidad.setCurrentText(producto.get("unidad", "Unidad"))
        self.campo_costo.setValue(float(producto.get("costo", 0) or 0))
        self.campo_precio.setValue(float(producto.get("precio_venta", 0) or 0))
        self.campo_impuesto.setValue(float(producto.get("impuesto_tarifa", 0) or 0))
        self.campo_minimo.setValue(float(producto.get("stock_minimo", 0) or 0))
        self.campo_maximo.setValue(float(producto.get("stock_maximo", 0) or 0))
        self.campo_stock.setValue(float(producto.get("stock", 0) or 0))
        self.campo_ubicacion.setText(producto.get("ubicacion", "") or "")
        self.check_activo.setChecked(bool(producto.get("activo", 1)))
        if producto.get("proveedor_id"):
            indice = self.campo_proveedor.findData(producto["proveedor_id"])
            if indice >= 0:
                self.campo_proveedor.setCurrentIndex(indice)

    def _calcular_margen(self) -> None:
        costo = self.campo_costo.value()
        precio = self.campo_precio.value()
        if precio <= 0:
            self.etiqueta_margen.setText("")
            return
        utilidad = precio - costo
        margen = utilidad / precio * 100.0
        texto = (f"Utilidad por unidad: {CONFIG.formatear_moneda(utilidad)}  ·  "
                 f"Margen: {CONFIG.formatear_numero(margen, 2)} %")
        if self.producto:
            stock = float(self.producto.get("stock", 0) or 0)
            texto += f"  ·  Existencia actual: {CONFIG.formatear_numero(stock, 2)}"
        if margen < 0:
            self.etiqueta_margen.setStyleSheet(f"color: {E.ROJO}; font-weight: 700;")
        else:
            self.etiqueta_margen.setStyleSheet(f"color: {E.VERDE}; font-weight: 700;")
        self.etiqueta_margen.setText(texto)

    def _verificar_codigo(self) -> None:
        codigo = self.campo_barras.text().strip()
        if not codigo:
            return
        existente = self.inv.buscar_por_codigo(codigo)
        if existente and (not self.producto or existente["id"] != self.producto["id"]):
            respuesta = QMessageBox.question(
                self, "Codigo ya registrado",
                f"El codigo {codigo} pertenece a:\n\n{existente['nombre']}\n\n"
                "Desea cargar ese producto para editarlo?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if respuesta == QMessageBox.Yes:
                self.producto = existente
                self._cargar(existente)
                self.setWindowTitle("Editar producto")
                self.campo_stock.setEnabled(False)
        self.campo_nombre.setFocus()

    def datos(self) -> dict:
        return {
            "codigo_barras": self.campo_barras.text().strip(),
            "codigo_interno": self.campo_codigo_interno.text().strip(),
            "nombre": self.campo_nombre.text().strip(),
            "descripcion": self.campo_descripcion.text().strip(),
            "categoria": self.campo_categoria.currentText().strip() or "General",
            "marca": self.campo_marca.text().strip(),
            "referencia": self.campo_referencia.text().strip(),
            "unidad": self.campo_unidad.currentText(),
            "costo": self.campo_costo.value(),
            "precio_venta": self.campo_precio.value(),
            "impuesto_tarifa": self.campo_impuesto.value(),
            "stock_minimo": self.campo_minimo.value(),
            "stock_maximo": self.campo_maximo.value(),
            "stock": self.campo_stock.value(),
            "ubicacion": self.campo_ubicacion.text().strip(),
            "proveedor_id": self.campo_proveedor.currentData(),
            "activo": self.check_activo.isChecked(),
            "usuario": self.usuario,
        }

    def _guardar(self) -> None:
        try:
            producto_id = self.inv.guardar_producto(
                self.datos(), self.producto["id"] if self.producto else None)
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        self.producto_id = producto_id
        self.accept()


# ================================================== DIALOGO CANTIDAD ESCANEO
class DialogoCantidad(QDialog):
    """Cantidad y costo para una linea escaneada."""

    def __init__(self, producto: dict, titulo: str = "Cantidad",
                 pedir_costo: bool = False, cantidad_inicial: float = 1,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setStyleSheet(E.HOJA)
        self.setMinimumWidth(430)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(20, 18, 20, 18)
        caja.setSpacing(10)

        nombre = QLabel(producto["nombre"])
        nombre.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {E.AZUL};")
        nombre.setWordWrap(True)
        caja.addWidget(nombre)
        detalle = QLabel(f"Codigo: {producto['codigo_barras']}  ·  "
                         f"Existencia: {CONFIG.formatear_numero(producto['stock'], 2)} "
                         f"{producto.get('unidad', '')}")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        caja.addWidget(detalle)
        caja.addSpacing(6)

        self.cantidad = QDoubleSpinBox()
        self.cantidad.setRange(0.01, 999999)
        self.cantidad.setDecimals(2)
        self.cantidad.setValue(float(cantidad_inicial or 1))
        self.cantidad.selectAll()
        formulario = QFormLayout()
        formulario.addRow("Cantidad", self.cantidad)
        self.costo = None
        if pedir_costo:
            self.costo = QDoubleSpinBox()
            self.costo.setRange(0, 9_999_999_999)
            self.costo.setDecimals(2)
            self.costo.setGroupSeparatorShown(True)
            self.costo.setValue(float(producto.get("costo", 0) or 0))
            formulario.addRow("Costo unitario", self.costo)
        caja.addLayout(formulario)
        caja.addSpacing(8)

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        aceptar = boton("Agregar")
        aceptar.clicked.connect(self.accept)
        pie.addWidget(cancelar)
        pie.addWidget(aceptar)
        caja.addLayout(pie)
        self.cantidad.returnPressed.connect(self.accept)
        QTimer.singleShot(40, self.cantidad.setFocus)

    def valores(self) -> tuple:
        return (self.cantidad.value(), self.costo.value() if self.costo else 0.0)


# ================================================ ENTRADA DE MERCANCIA
class PanelEntradaMercancia(QWidget):
    """Ingreso de mercancia con lector de codigo de barras, rapido y sin buscar.

    Recibe la fachada de inventario: la lectura viene del servicio de consulta
    del contenedor y la escritura entra por los casos de uso. El panel no
    instancia repositorios ni arma SQL.
    """

    cambio = Signal()

    def __init__(self, inventario, usuario: str, parent=None):
        super().__init__(parent)
        self.inv = inventario
        self.usuario = usuario
        self.lineas: list = []
        self._construir()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        recuadro = QFrame()
        recuadro.setObjectName("franja")
        caja_escaneo = QVBoxLayout(recuadro)
        caja_escaneo.setContentsMargins(16, 14, 16, 14)
        etiqueta = QLabel("1. Escanee el codigo de barras del producto")
        etiqueta.setObjectName("seccionTitulo")
        caja_escaneo.addWidget(etiqueta)
        self.entrada = QLineEdit()
        self.entrada.setObjectName("escaner")
        self.entrada.setPlaceholderText(
            "Codigo de barras  →  Enter   (el lector escribe y confirma solo)")
        self.entrada.returnPressed.connect(self._escanear)
        caja_escaneo.addWidget(self.entrada)

        # Buscador inteligente por codigo o por nombre
        self.buscador = BuscadorProductos(self.window(), self.inv)
        self.buscador.elegido.connect(self._producto_elegido)
        self.buscador.instalar_en(self.entrada, minimo=1)

        self.mensaje = QLabel("Escanee el codigo de barras, o escriba parte del nombre "
                              "del producto y elijalo de la lista.")
        self.mensaje.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        caja_escaneo.addWidget(self.mensaje)
        principal.addWidget(recuadro)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(12)

        # Tabla de lineas escaneadas
        columna_tabla = QVBoxLayout()
        columna_tabla.addWidget(titulo_seccion("2. Productos escaneados"))
        self.tabla = Tabla(["Codigo", "Producto", "Cantidad", "Costo unitario",
                            "Total", "Existencia"])
        self.tabla.setColumnWidth(1, 320)
        self.tabla.cellDoubleClicked.connect(self._editar_linea)
        columna_tabla.addWidget(self.tabla)

        botones = QHBoxLayout()
        eliminar = boton("Quitar linea seleccionada", "secundario")
        eliminar.clicked.connect(self._quitar_linea)
        editar = boton("Editar cantidad", "secundario")
        editar.clicked.connect(lambda: self._editar_linea(self.tabla.currentRow(), 0))
        limpiar = boton("Vaciar lista", "secundario")
        limpiar.clicked.connect(self._vaciar)
        botones.addWidget(editar)
        botones.addWidget(eliminar)
        botones.addWidget(limpiar)
        botones.addStretch()
        columna_tabla.addLayout(botones)
        cuerpo.addLayout(columna_tabla, 3)

        # Datos de la entrada
        columna_datos = QVBoxLayout()
        columna_datos.addWidget(titulo_seccion("3. Datos de la entrada"))
        formulario = QFrame()
        formulario.setObjectName("tarjeta")
        caja_form = QVBoxLayout(formulario)
        caja_form.setContentsMargins(14, 12, 14, 12)
        caja_form.setSpacing(8)
        self.campo_referencia = QLineEdit()
        self.campo_referencia.setPlaceholderText("Ej: Factura del proveedor 4587")
        self.campo_observacion = QLineEdit()
        self.campo_observacion.setPlaceholderText("Observaciones de la entrada")
        self.combo_origen = QComboBox()
        self.combo_origen.addItems(["Compra a proveedor", "Devolucion de cliente",
                                    "Traslado entre bodegas", "Otro ingreso"])
        caja_form.addWidget(campo("Documento o referencia", self.campo_referencia))
        caja_form.addWidget(campo("Origen", self.combo_origen))
        caja_form.addWidget(campo("Observaciones", self.campo_observacion))
        columna_datos.addWidget(formulario)

        resumen = QFrame()
        resumen.setObjectName("tarjeta")
        caja_resumen = QVBoxLayout(resumen)
        caja_resumen.setContentsMargins(14, 12, 14, 12)
        self.resumen = QLabel("0 productos  ·  0 unidades")
        self.resumen.setObjectName("kpiValor")
        self.resumen.setStyleSheet(f"color: {E.AZUL}; font-size: 13pt; font-weight: 700;")
        caja_resumen.addWidget(QLabel("Resumen de la entrada"))
        caja_resumen.addWidget(self.resumen)
        columna_datos.addWidget(resumen)

        registrar = boton("Registrar entrada y actualizar existencias", "exito")
        registrar.setMinimumHeight(44)
        registrar.clicked.connect(self._registrar)
        columna_datos.addWidget(registrar)
        self.aviso = QLabel("")
        self.aviso.setWordWrap(True)
        columna_datos.addWidget(self.aviso)
        columna_datos.addStretch()
        cuerpo.addLayout(columna_datos, 2)

        principal.addLayout(cuerpo, 1)

    # ------------------------------------------------------------ escaneo
    def _escanear(self) -> None:
        codigo = self.entrada.text().strip()
        if not codigo:
            return
        product = self.inv.buscar_por_codigo(codigo)
        if product is None:
            respuesta = QMessageBox.question(
                self, "Producto no registrado",
                f"El codigo {codigo} no existe en el catalogo.\n\n"
                "Desea registrarlo ahora?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if respuesta == QMessageBox.Yes:
                self._nuevo_producto(codigo)
            self.entrada.clear()
            return
        self._agregar_linea(product)
        self.entrada.clear()

    def _producto_elegido(self, producto: dict) -> None:
        self._agregar_linea(producto)
        self.entrada.clear()

    def _agregar_linea(self, producto: dict) -> None:
        if producto.get("stock", 0) is None:
            producto["stock"] = 0
        dialogo = DialogoCantidad(producto, "Cantidad a ingresar", pedir_costo=True,
                                  parent=self)
        if dialogo.exec() != QDialog.Accepted:
            return
        cantidad, costo = dialogo.valores()
        for linea in self.lineas:
            if linea["producto_id"] == producto["id"]:
                linea["cantidad"] += cantidad
                linea["costo_unitario"] = costo or linea["costo_unitario"]
                self._refrescar()
                return
        self.lineas.append({
            "producto_id": producto["id"],
            "codigo_barras": producto["codigo_barras"],
            "descripcion": producto["nombre"],
            "cantidad": cantidad,
            "costo_unitario": costo,
            "stock": producto.get("stock", 0),
            "unidad": producto.get("unidad", "Unidad"),
        })
        self._refrescar()

    def _avisar(self, texto: str, color: str = None) -> None:
        self.aviso.setStyleSheet(f"color: {color or E.TEXTO_SUAVE}; "
                                 "font-size: 9pt; font-weight: 600;")
        self.aviso.setText(texto)

    def _nuevo_producto(self, codigo: str) -> None:
        proveedores = self._proveedores()
        dialogo = DialogoProducto(self.inv, self.inv.categorias(), proveedores,
                                  codigo_inicial=codigo, usuario=self.usuario, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            producto = self.inv.obtener(dialogo.producto_id)
            if producto:
                self._agregar_linea(producto)

    def _proveedores(self) -> list:
        from database import BD
        return BD.todos("SELECT id, nombre FROM proveedores ORDER BY nombre")

    def _refrescar(self) -> None:
        self.tabla.setRowCount(0)
        total = 0.0
        unidades = 0.0
        for linea in self.lineas:
            valor = linea["cantidad"] * linea["costo_unitario"]
            total += valor
            unidades += linea["cantidad"]
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            self.tabla.setItem(fila, 0, QTableWidgetItem(linea["codigo_barras"]))
            self.tabla.setItem(fila, 1, QTableWidgetItem(linea["descripcion"]))
            self.tabla.setItem(fila, 2, QTableWidgetItem(
                CONFIG.formatear_numero(linea["cantidad"], 2)))
            self.tabla.setItem(fila, 3, QTableWidgetItem(
                CONFIG.formatear_moneda(linea["costo_unitario"])))
            self.tabla.setItem(fila, 4, QTableWidgetItem(CONFIG.formatear_moneda(valor)))
            self.tabla.setItem(fila, 5, QTableWidgetItem(
                CONFIG.formatear_numero(linea.get("stock", 0), 2)))
        self.resumen.setText(f"{len(self.lineas)} productos  ·  "
                             f"{CONFIG.formatear_numero(unidades, 2)} unidades  ·  "
                             f"{CONFIG.formatear_moneda(total)}")
        self.tabla.resizeColumnsToContents()

    def _fila_seleccionada(self) -> int:
        return self.tabla.currentRow()

    def _editar_linea(self, fila: int, columna: int) -> None:
        if fila < 0 or fila >= len(self.lineas):
            return
        linea = self.lineas[fila]
        producto = self.inv.obtener(linea["producto_id"])
        if not producto:
            return
        dialogo = DialogoCantidad(producto, "Editar linea", pedir_costo=True,
                                  cantidad_inicial=linea["cantidad"], parent=self)
        if dialogo.exec() == QDialog.Accepted:
            cantidad, costo = dialogo.valores()
            linea["cantidad"] = cantidad
            linea["costo_unitario"] = costo
            self._refrescar()

    def _quitar_linea(self) -> None:
        fila = self._fila_seleccionada()
        if fila < 0 or fila >= len(self.lineas):
            aviso(self, "Seleccione la linea que desea quitar.")
            return
        self.lineas.pop(fila)
        self._refrescar()

    def _vaciar(self) -> None:
        if not self.lineas:
            return
        if confirmar(self, "Desea vaciar la lista de productos escaneados?"):
            self.lineas.clear()
            self._refrescar()

    # ---------------------------------------------------------- registrar
    def _registrar(self) -> None:
        if not self.lineas:
            aviso(self, "Escanee al menos un producto antes de registrar la entrada.")
            return
        pendientes = [l for l in self.lineas if l["cantidad"] > 0]
        if not pendientes:
            aviso(self, "Las lineas escaneadas no tienen cantidad por ingresar.")
            return
        if not confirmar(self, f"Se ingresaran {len(pendientes)} productos al inventario. "
                               "Desea continuar?"):
            return
        try:
            self.inv.entrada_mercancia(
                pendientes, self.usuario,
                referencia=self.campo_referencia.text().strip(),
                origen="ENTRADA",
                observacion=self.campo_observacion.text().strip())
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        resumen = " | ".join(
            f"{l['descripcion']} x {l['cantidad']:.2f}" for l in pendientes[:6])
        from database import BD
        self.lineas.clear()
        self.campo_referencia.clear()
        self.campo_observacion.clear()
        self._refrescar()
        self._avisar("Entrada registrada. Existencias actualizadas.", E.VERDE)
        self.cambio.emit()
        aviso(self, f"Entrada de mercancia registrada correctamente.\n\n{resumen}")

    def escanear_codigo(self, codigo: str) -> None:
        """Permite disparar el escaneo desde la ventana principal."""
        self.entrada.setText(codigo)
        self._escanear()
        self.entrada.setFocus()


# ====================================================== PANEL DE INVENTARIO
class PanelInventario(QWidget):
    """Catalogo, alertas y movimientos.

    Recibe la fachada de inventario, igual que el panel de entrada: la
    lectura sale del servicio de consulta y la escritura de los casos de uso.
    """

    def __init__(self, inventario, usuario: str, parent=None):
        super().__init__(parent)
        self.inv = inventario
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(0)

        self.tabs = QTabWidget()
        principal.addWidget(self.tabs)

        # --- Pestana: existencias
        pestana_stock = QWidget()
        caja = QVBoxLayout(pestana_stock)
        caja.setContentsMargins(12, 12, 12, 12)
        caja.setSpacing(10)

        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por nombre, codigo, referencia o marca...")
        self.busqueda.textChanged.connect(self.refrescar_stock)
        self.combo_categoria = QComboBox()
        self.combo_categoria.currentIndexChanged.connect(self.refrescar_stock)
        self.combo_orden = QComboBox()
        self.combo_orden.addItems(["Ordenar por nombre", "Ordenar por codigo",
                                   "Ordenar por marca", "Ordenar por categoria",
                                   "Ordenar por existencia", "Ordenar por precio"])
        self.combo_orden.currentIndexChanged.connect(self.refrescar_stock)
        self.check_inactivos = QCheckBox("Incluir inactivos")
        self.check_inactivos.stateChanged.connect(self.refrescar_stock)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(self.combo_categoria, 1)
        filtros.addWidget(self.combo_orden, 1)
        filtros.addWidget(self.check_inactivos)
        caja.addLayout(filtros)

        acciones = QHBoxLayout()
        nuevo = boton("Registrar producto nuevo (F2)")
        nuevo.clicked.connect(lambda: self.nuevo_producto())
        editar = boton("Editar producto", "secundario")
        editar.clicked.connect(self.editar_producto)
        ajuste = boton("Ajustar existencia", "secundario")
        ajuste.clicked.connect(self.ajustar)
        cambiar_precio = boton("Cambiar precio", "secundario")
        cambiar_precio.clicked.connect(self.cambiar_precio)
        listas = boton("Listas de precios", "secundario")
        listas.clicked.connect(self.editar_listas_precios)
        estado_btn = boton("Activar / Desactivar", "secundario")
        estado_btn.clicked.connect(self.alternar_estado)
        historial = boton("Ver historial", "secundario")
        historial.clicked.connect(self.ver_historial_producto)
        importar = boton("Importar Excel/CSV", "secundario")
        importar.clicked.connect(self.importar_catalogo)
        plantilla = boton("Plantilla", "secundario")
        plantilla.clicked.connect(self.descargar_plantilla)
        exportar = boton("Exportar", "secundario")
        exportar.clicked.connect(self.exportar)
        limpiar_demo = boton("Vaciar ejemplo", "peligro")
        limpiar_demo.setToolTip(
            "Borra los productos de demostracion. Nunca toca los productos reales.")
        limpiar_demo.clicked.connect(self.vaciar_catalogo_demo)
        for w in (nuevo, editar, ajuste, cambiar_precio, listas, estado_btn, historial):
            acciones.addWidget(w)
        acciones.addStretch()
        for w in (plantilla, importar, limpiar_demo, exportar):
            acciones.addWidget(w)
        caja.addLayout(acciones)

        self.tabla = Tabla(["Codigo de barras", "Producto", "Categoria", "Marca",
                            "Existencia", "Minimo", "Costo", "Precio", "Utilidad",
                            "Ubicacion"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.editar_producto())
        caja.addWidget(self.tabla)

        self.pie_stock = QLabel()
        self.pie_stock.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        caja.addWidget(self.pie_stock)
        self.tabs.addTab(pestana_stock, "Existencias")

        # --- Pestana: alertas
        pestana_alertas = QWidget()
        caja_alertas = QVBoxLayout(pestana_alertas)
        caja_alertas.setContentsMargins(12, 12, 12, 12)
        caja_alertas.addWidget(titulo_seccion("Productos con existencias bajas"))
        self.tabla_bajas = Tabla(["Codigo", "Producto", "Existencia", "Minimo",
                                  "Faltante sugerido", "Proveedor"])
        caja_alertas.addWidget(self.tabla_bajas)
        caja_alertas.addWidget(titulo_seccion("Productos agotados"))
        self.tabla_agotados = Tabla(["Codigo", "Producto", "Categoria", "Minimo",
                                     "Costo", "Precio"])
        caja_alertas.addWidget(self.tabla_agotados)
        caja_alertas.addWidget(titulo_seccion("Sin movimiento reciente / Margen negativo"))
        self.tabla_otras_alertas = Tabla(["Tipo de alerta", "Codigo", "Producto",
                                          "Existencia", "Detalle"])
        caja_alertas.addWidget(self.tabla_otras_alertas)
        self.tabs.addTab(pestana_alertas, "Alertas de existencias")

        # --- Pestana: movimientos (Kardex)
        pestana_mov = QWidget()
        caja_mov = QVBoxLayout(pestana_mov)
        caja_mov.setContentsMargins(12, 12, 12, 12)
        filtros_mov = QHBoxLayout()
        self.combo_tipo_mov = QComboBox()
        self.combo_tipo_mov.addItems([
            "Todos", "ENTRADA", "ENTRADA_COMPRA", "SALIDA", "SALIDA_VENTA",
            "SALIDA_CONSUMO", "DEVOLUCION", "DEVOLUCION_CLIENTE",
            "DEVOLUCION_PROVEEDOR", "AJUSTE", "AJUSTE_POSITIVO",
            "AJUSTE_NEGATIVO", "TRASLADO", "INICIAL",
        ])
        self.combo_tipo_mov.currentIndexChanged.connect(self.refrescar_movimientos)
        self.busqueda_mov = QLineEdit()
        self.busqueda_mov.setPlaceholderText("Buscar producto o referencia...")
        self.busqueda_mov.textChanged.connect(self.refrescar_movimientos)
        btn_mov = boton("Registrar movimiento (consumo / traslado / devolucion)", "secundario")
        btn_mov.clicked.connect(self.registrar_movimiento)
        filtros_mov.addWidget(QLabel("Tipo de movimiento"))
        filtros_mov.addWidget(self.combo_tipo_mov)
        filtros_mov.addWidget(self.busqueda_mov, 2)
        filtros_mov.addWidget(btn_mov)
        caja_mov.addLayout(filtros_mov)
        self.tabla_mov = Tabla(["Fecha", "Documento", "Producto", "Codigo", "Tipo",
                                "Entrada", "Salida", "Saldo", "Costo unit.", "Usuario"])
        caja_mov.addWidget(self.tabla_mov)
        self.tabs.addTab(pestana_mov, "Kardex y movimientos")

        QShortcut(QKeySequence("F2"), self, activated=lambda: self.nuevo_producto())

    # ------------------------------------------------------------ refrescos
    def refrescar(self) -> None:
        categorias = ["Todas"] + self.inv.categorias()
        actual = self.combo_categoria.currentText()
        self.combo_categoria.blockSignals(True)
        self.combo_categoria.clear()
        self.combo_categoria.addItems(categorias)
        indice = self.combo_categoria.findText(actual)
        self.combo_categoria.setCurrentIndex(max(indice, 0))
        self.combo_categoria.blockSignals(False)
        self.refrescar_stock()
        self.refrescar_alertas()
        self.refrescar_movimientos()

    def refrescar_stock(self) -> None:
        filtro = self.busqueda.text().strip()
        categoria = self.combo_categoria.currentText()
        orden = {
            "Ordenar por nombre": "nombre",
            "Ordenar por codigo": "barras",
            "Ordenar por marca": "marca",
            "Ordenar por categoria": "categoria",
            "Ordenar por existencia": "stock",
            "Ordenar por precio": "precio",
        }.get(self.combo_orden.currentText(), "nombre")
        solo_activos = not self.check_inactivos.isChecked()
        productos = self.inv.listar(filtro, categoria, solo_activos=solo_activos, orden=orden)
        self.tabla.setRowCount(0)
        valor_costo = 0.0
        for p in productos:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            stock = float(p.get("stock") or 0)
            minimo = float(p.get("stock_minimo") or 0)
            costo = float(p.get("costo") or 0)
            precio = float(p.get("precio_venta") or 0)
            activo = bool(p.get("activo", 1))
            valor_costo += stock * costo
            nombre_txt = p["nombre"] + ("" if activo else " [INACTIVO]")
            valores = [
                str(p["codigo_barras"]),
                nombre_txt,
                p.get("categoria") or "",
                p.get("marca") or "",
                CONFIG.formatear_numero(stock, 2),
                CONFIG.formatear_numero(minimo, 2),
                CONFIG.formatear_moneda(costo),
                CONFIG.formatear_moneda(precio),
                CONFIG.formatear_moneda(precio - costo),
                p.get("ubicacion") or "",
            ]
            fondo = None
            color_txt = None
            if not activo:
                fondo = QColor("#F1F4F8")
                color_txt = QColor("#7A8492")
            elif stock <= 0:
                fondo = QColor("#FDECEC")
                color_txt = QColor("#B42318")
            elif stock <= minimo:
                fondo = QColor("#FFF4E5")
                color_txt = QColor("#B54708")
            for col, texto in enumerate(valores):
                item = QTableWidgetItem(texto)
                if fondo is not None:
                    item.setBackground(fondo)
                if color_txt is not None and col in (1, 4):
                    item.setForeground(color_txt)
                self.tabla.setItem(fila, col, item)
        self.pie_stock.setText(f"{len(productos)} productos  ·  "
                               f"Valor del inventario al costo: "
                               f"{CONFIG.formatear_moneda(valor_costo)}")

    def refrescar_alertas(self) -> None:
        bajas = self.inv.stock_bajo()
        self.tabla_bajas.setRowCount(0)
        for p in bajas:
            fila = self.tabla_bajas.rowCount()
            self.tabla_bajas.insertRow(fila)
            faltante = max(float(p.get("stock_minimo") or 0) * 2
                           - float(p.get("stock") or 0), 0)
            valores = [p["codigo_barras"], p["nombre"],
                       CONFIG.formatear_numero(p.get("stock") or 0, 2),
                       CONFIG.formatear_numero(p.get("stock_minimo") or 0, 2),
                       CONFIG.formatear_numero(faltante, 2), p.get("proveedor") or ""]
            for columna, valor in enumerate(valores):
                self.tabla_bajas.setItem(fila, columna, QTableWidgetItem(str(valor)))

        agotados = self.inv.agotados()
        self.tabla_agotados.setRowCount(0)
        for p in agotados:
            fila = self.tabla_agotados.rowCount()
            self.tabla_agotados.insertRow(fila)
            valores = [p["codigo_barras"], p["nombre"], p.get("categoria") or "",
                       CONFIG.formatear_numero(p.get("stock_minimo") or 0, 2),
                       CONFIG.formatear_moneda(p.get("costo") or 0),
                       CONFIG.formatear_moneda(p.get("precio_venta") or 0)]
            for columna, valor in enumerate(valores):
                self.tabla_agotados.setItem(fila, columna, QTableWidgetItem(str(valor)))

        self.tabla_otras_alertas.setRowCount(0)
        dias = CONFIG.entero("dias_sin_movimiento_alerta", 30)
        if hasattr(self.inv, "productos_sin_movimiento"):
            for p in self.inv.productos_sin_movimiento(dias):
                fila = self.tabla_otras_alertas.rowCount()
                self.tabla_otras_alertas.insertRow(fila)
                ult = fecha_legible(p.get("ultimo_movimiento") or "") or "Sin movimientos"
                for col, val in enumerate([
                    f"Sin movimiento (+{dias}d)", p["codigo_barras"], p["nombre"],
                    CONFIG.formatear_numero(p.get("stock") or 0, 2),
                    f"Ultimo: {ult}",
                ]):
                    self.tabla_otras_alertas.setItem(fila, col, QTableWidgetItem(str(val)))
        if hasattr(self.inv, "productos_margen_negativo"):
            for p in self.inv.productos_margen_negativo():
                fila = self.tabla_otras_alertas.rowCount()
                self.tabla_otras_alertas.insertRow(fila)
                dif = float(p.get("precio_venta") or 0) - float(p.get("costo") or 0)
                for col, val in enumerate([
                    "Margen negativo / precio cero", p["codigo_barras"], p["nombre"],
                    CONFIG.formatear_numero(p.get("stock") or 0, 2),
                    f"Diferencia: {CONFIG.formatear_moneda(dif)}",
                ]):
                    item = QTableWidgetItem(str(val))
                    item.setForeground(QColor("#B42318"))
                    self.tabla_otras_alertas.setItem(fila, col, item)

    def refrescar_movimientos(self) -> None:
        tipo = self.combo_tipo_mov.currentText()
        movimientos = self.inv.movimientos(tipo=tipo, limite=400)
        filtro = self.busqueda_mov.text().strip().lower()
        self.tabla_mov.setRowCount(0)
        for m in movimientos:
            if filtro and filtro not in str(m.get("producto") or "").lower() \
                    and filtro not in str(m.get("referencia") or "").lower():
                continue
            fila = self.tabla_mov.rowCount()
            self.tabla_mov.insertRow(fila)
            cant = float(m.get("cantidad") or 0)
            entrada = CONFIG.formatear_numero(cant, 2) if cant > 0 else ""
            salida = CONFIG.formatear_numero(abs(cant), 2) if cant < 0 else ""
            valores = [
                fecha_legible(m.get("fecha")),
                m.get("referencia") or "",
                m.get("producto") or "",
                m.get("codigo_barras") or "",
                m.get("tipo") or "",
                entrada,
                salida,
                CONFIG.formatear_numero(m.get("saldo") or 0, 2),
                CONFIG.formatear_moneda(m.get("costo_unitario") or 0),
                m.get("usuario") or "",
            ]
            for columna, valor in enumerate(valores):
                self.tabla_mov.setItem(fila, columna, QTableWidgetItem(str(valor)))

    # ------------------------------------------------------------ acciones
    def producto_seleccionado(self) -> dict:
        fila = self.tabla.currentRow()
        if fila < 0:
            return None
        codigo = self.tabla.item(fila, 0).text() if self.tabla.item(fila, 0) else ""
        return self.inv.buscar_por_codigo(codigo)

    def nuevo_producto(self) -> None:
        from database import BD
        proveedores = BD.todos("SELECT id, nombre FROM proveedores ORDER BY nombre")
        dialogo = DialogoProducto(self.inv, self.inv.categorias(), proveedores,
                                  usuario=self.usuario, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()

    def editar_producto(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione un producto en la lista.")
            return
        from database import BD
        proveedores = BD.todos("SELECT id, nombre FROM proveedores ORDER BY nombre")
        dialogo = DialogoProducto(self.inv, self.inv.categorias(), proveedores,
                                  producto=producto, usuario=self.usuario, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()

    def ajustar(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione el producto al que desea ajustar la existencia.")
            return
        from PySide6.QtWidgets import QInputDialog
        cantidad, aceptado = QInputDialog.getDouble(
            self, "Ajustar existencia",
            f"{producto['nombre']}\nExistencia actual: "
            f"{CONFIG.formatear_numero(producto['stock'], 2)}\n\nNueva existencia:",
            float(producto["stock"]), -999999, 999999, 2)
        if not aceptado:
            return
        from PySide6.QtWidgets import QInputDialog as QID
        motivo, aceptado = QID.getText(self, "Ajustar existencia", "Motivo del ajuste:")
        if not aceptado:
            return
        try:
            self.inv.ajustar_inventario(producto["id"], cantidad, self.usuario,
                                        motivo or "Ajuste manual")
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        self.refrescar()

    def cambiar_precio(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione un producto.")
            return
        from PySide6.QtWidgets import QInputDialog
        precio, aceptado = QInputDialog.getDouble(
            self, "Cambiar precio de venta",
            f"{producto['nombre']}\nPrecio actual: "
            f"{CONFIG.formatear_moneda(producto['precio_venta'])}\n\nNuevo precio:",
            float(producto["precio_venta"]), 0, 9_999_999_999, 2)
        if not aceptado:
            return
        datos = dict(producto)
        datos["precio_venta"] = precio
        datos["usuario"] = self.usuario
        try:
            self.inv.guardar_producto(datos, producto["id"])
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        self.refrescar()

    def alternar_estado(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione un producto.")
            return
        nuevo = not bool(producto.get("activo", 1))
        accion = "activar" if nuevo else "desactivar"
        if not confirmar(self, f"Desea {accion} '{producto['nombre']}'?"):
            return
        try:
            self.inv.cambiar_estado_producto(producto["id"], nuevo, self.usuario)
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.refrescar()

    def editar_listas_precios(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione un producto para asignar sus listas de precios.")
            return
        listas = self.inv.precios_producto(producto["id"])
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Listas de precios - {producto['nombre']}")
        dlg.setMinimumWidth(440)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        caja.setContentsMargins(18, 16, 18, 16)
        caja.setSpacing(10)
        caja.addWidget(QLabel(
            f"Precio base: {CONFIG.formatear_moneda(producto['precio_venta'])}\n"
            "Deje 0 para calcular automaticamente con el porcentaje de descuento de la lista:"))
        form = QFormLayout()
        controles = []
        for l in listas:
            sp = QDoubleSpinBox()
            sp.setRange(0, 9_999_999_999)
            sp.setDecimals(2)
            sp.setGroupSeparatorShown(True)
            sp.setValue(float(l.get("precio") or 0))
            form.addRow(f"{l['nombre']} (-{l['descuento_pct']}%)", sp)
            controles.append((l["lista_id"], sp))
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(dlg.reject)
        guardar = boton("Guardar precios", "exito")
        def _ok():
            for lid, sp in controles:
                self.inv.guardar_precio_lista(producto["id"], lid, sp.value())
            dlg.accept()
        guardar.clicked.connect(_ok)
        pie.addWidget(cancelar)
        pie.addWidget(guardar)
        caja.addLayout(pie)
        dlg.exec()

    def registrar_movimiento(self) -> None:
        productos = self.inv.listar()
        if not productos:
            aviso(self, "No hay productos registrados.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Registrar movimiento de inventario (Kardex)")
        dlg.setMinimumWidth(480)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        caja.setContentsMargins(18, 16, 18, 16)
        caja.setSpacing(10)
        form = QFormLayout()
        combo_prod = QComboBox()
        for p in productos:
            combo_prod.addItem(f"{p['nombre']} ({p['codigo_barras']}) [Stock: {p['stock']}]",
                               p["id"])
        sel = self.producto_seleccionado()
        if sel:
            idx = combo_prod.findData(sel["id"])
            if idx >= 0:
                combo_prod.setCurrentIndex(idx)
        combo_tipo = QComboBox()
        for codigo, etiqueta in (
            ("SALIDA_CONSUMO", "Salida por consumo interno"),
            ("DEVOLUCION_CLIENTE", "Devolucion de cliente (entrada)"),
            ("DEVOLUCION_PROVEEDOR", "Devolucion a proveedor (salida)"),
            ("AJUSTE_POSITIVO", "Ajuste positivo (entrada)"),
            ("AJUSTE_NEGATIVO", "Ajuste negativo (salida)"),
            ("TRASLADO", "Traslado entre ubicaciones"),
        ):
            combo_tipo.addItem(etiqueta, codigo)
        spin_cant = QDoubleSpinBox()
        spin_cant.setRange(0.01, 999999)
        spin_cant.setDecimals(2)
        spin_cant.setValue(1)
        campo_ref = QLineEdit()
        campo_ref.setPlaceholderText("Documento, bodega destino o referencia")
        campo_obs = QLineEdit()
        form.addRow("Producto", combo_prod)
        form.addRow("Tipo de movimiento", combo_tipo)
        form.addRow("Cantidad", spin_cant)
        form.addRow("Documento / Referencia", campo_ref)
        form.addRow("Observacion", campo_obs)
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(dlg.reject)
        guardar = boton("Registrar movimiento", "exito")
        def _reg():
            try:
                self.inv.registrar_movimiento_manual(
                    combo_prod.currentData(), combo_tipo.currentData(),
                    spin_cant.value(), self.usuario,
                    campo_ref.text().strip(), campo_obs.text().strip())
            except Exception as exc:  # noqa: BLE001
                error(dlg, str(exc))
                return
            dlg.accept()
        guardar.clicked.connect(_reg)
        pie.addWidget(cancelar)
        pie.addWidget(guardar)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()

    def descargar_plantilla(self) -> None:
        import os
        sugerido = os.path.join(os.path.expanduser("~"), "plantilla_productos.xlsx")
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar plantilla de importacion", sugerido,
            "Excel (*.xlsx);;CSV (*.csv)")
        if not ruta:
            return
        try:
            self.inv.generar_plantilla_productos(ruta)
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        aviso(self, f"Plantilla guardada en:\n{ruta}")

    def importar_catalogo(self) -> None:
        import os
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Importar productos desde Excel o CSV",
            os.path.expanduser("~"), "Archivos (*.xlsx *.csv)")
        if not ruta:
            return
        try:
            res = self.inv.importar_productos_archivo(ruta, self.usuario)
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.refrescar()
        detalle = (f"Importacion finalizada.\n\n"
                   f"Productos creados: {res['creados']}\n"
                   f"Productos actualizados: {res['actualizados']}\n"
                   f"Errores: {len(res['errores'])}")
        if res["errores"]:
            detalle += "\n\nPrimeros avisos:\n" + "\n".join(res["errores"][:5])
        aviso(self, detalle)

    def ver_historial_producto(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione un producto.")
            return
        DialogoHistorialProducto(self.inv, producto, parent=self).exec()

    def actualizar_proveedores(self) -> None:
        self.refrescar()

    def vaciar_catalogo_demo(self) -> None:
        """Borra el catalogo de ejemplo sin tocar los productos reales."""
        import os
        from database import BD
        from infraestructura.persistencia.conexion import ConexionSqlite
        from infraestructura.persistencia.limpiar_demo import LimpiadorCatalogoDemo
        from infraestructura.persistencia.repositorio_productos import (
            RepositorioProductosSqlite)
        # El limpiador necesita el repositorio de productos (tiene_historial),
        # no la fachada: se arma sobre la misma base, sin que el panel la conozca.
        conexion = ConexionSqlite(os.path.abspath(BD.ruta))
        repositorio = RepositorioProductosSqlite(conexion)
        limpiador = LimpiadorCatalogoDemo(conexion, repositorio)
        estado = limpiador.contar()
        if not estado["marcados"]:
            aviso(self, "No hay productos marcados como catalogo de ejemplo.\n\n"
                        "Los productos de demostracion se marcan con su codigo; "
                        "sin esa marca el sistema no borra nada.")
            return
        detalle = (f"Productos de ejemplo marcados: {estado['marcados']}\n"
                   f"  · Se borraran (sin historial): {estado['eliminables']}\n"
                   f"  · Se conservaran desactivados (con historial): "
                   f"{estado['con_historial']}")
        if not confirmar(self, detalle + "\n\nDesea continuar?\n\n"
                         "Los productos reales no se tocan."):
            return
        try:
            resultado = limpiador.ejecutar(self.usuario, confirmado=True)
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.refrescar()
        aviso(self, f"Catalogo de ejemplo vaciado.\n\n"
                    f"Eliminados: {resultado['eliminados']}\n"
                    f"Desactivados por tener historial: {resultado['desactivados']}\n"
                    f"Productos reales conservados: {resultado['conservados']}")

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        DialogoExportar(self, "Inventario disponible",
                        ["Codigo", "Producto", "Categoria", "Marca", "Existencia",
                         "Minimo", "Costo", "Precio", "Valor al costo"],
                        [[p["codigo_barras"], p["nombre"], p["categoria"], p["marca"],
                          p["stock"], p["stock_minimo"], p["costo"], p["precio_venta"],
                          float(p["stock"]) * float(p["costo"])]
                         for p in self.inv.listar()],
                        subtitulo="Inventario disponible a la fecha",
                        totales={"Valor del inventario al costo":
                                 self.inv.valor_inventario("costo"),
                                 "Valor del inventario a la venta":
                                 self.inv.valor_inventario("venta")}).exec()


class DialogoHistorialProducto(QDialog):
    """Historial completo de entradas y salidas de un producto."""

    def __init__(self, inventario, producto: dict, parent=None):
        super().__init__(parent)
        self.inv = inventario
        self.producto = producto
        self._construir()

    def _construir(self) -> None:
        self.setWindowTitle(f"Historial de {self.producto['nombre']}")
        self.setMinimumSize(880, 620)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(18, 16, 18, 16)
        caja.setSpacing(10)

        encabezado = QLabel(f"{self.producto['nombre']}  ·  "
                            f"Codigo {self.producto['codigo_barras']}")
        encabezado.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(encabezado)

        self.tabla = Tabla(["Fecha", "Tipo", "Cantidad", "Saldo", "Costo",
                            "Referencia", "Origen", "Usuario", "Observacion"])
        caja.addWidget(self.tabla, 1)

        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(self.accept)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(cerrar)
        caja.addLayout(fila)

        self._cargar()

    def _cargar(self) -> None:
        movimientos = self.inv.historial_producto(self.producto["id"])
        self.tabla.setRowCount(0)
        for m in movimientos:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            valores = [fecha_legible(m.get("fecha")), m.get("tipo") or "",
                       CONFIG.formatear_numero(m.get("cantidad") or 0, 2),
                       CONFIG.formatear_numero(m.get("saldo") or 0, 2),
                       CONFIG.formatear_moneda(m.get("costo_unitario") or 0),
                       m.get("referencia") or "", m.get("origen") or "",
                       m.get("usuario") or "", m.get("observacion") or ""]
            for columna, valor in enumerate(valores):
                self.tabla.setItem(fila, columna, QTableWidgetItem(str(valor)))
