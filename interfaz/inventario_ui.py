# -*- coding: utf-8 -*-
"""
Modulo de inventario: catalogo, entrada de mercancia por codigo de barras,
alertas de existencias y consulta del historial de movimientos.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFormLayout, QFrame, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QSpinBox, QSplitter, QTabWidget, QVBoxLayout,
                               QWidget)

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
        self.campo_stock = QDoubleSpinBox()
        self.campo_stock.setRange(-999999, 999999)
        self.campo_stock.setDecimals(2)
        self.campo_ubicacion = QLineEdit()
        self.campo_proveedor = QComboBox()
        self.campo_proveedor.addItem("Sin proveedor asignado", None)
        for proveedor in proveedores:
            self.campo_proveedor.addItem(proveedor["nombre"], proveedor["id"])

        campos = [
            ("Nombre del producto *", self.campo_nombre, 0, 0, 1, 3),
            ("Descripcion", self.campo_descripcion, 1, 0, 1, 3),
            ("Categoria", self.campo_categoria, 2, 0),
            ("Marca", self.campo_marca, 2, 1),
            ("Referencia", self.campo_referencia, 2, 2),
            ("Unidad de medida", self.campo_unidad, 3, 0),
            ("Costo de compra", self.campo_costo, 3, 1),
            ("Precio de venta *", self.campo_precio, 3, 2),
            ("Impuesto (%)", self.campo_impuesto, 4, 0),
            ("Existencia minima", self.campo_minimo, 4, 1),
            ("Ubicacion en bodega", self.campo_ubicacion, 4, 2),
            ("Proveedor habitual", self.campo_proveedor, 5, 0, 1, 2),
            ("Existencia inicial", self.campo_stock, 5, 2),
        ]
        for etiqueta, widget, fila, columna, *resto in campos:
            columnas = resto[0] if resto else 1
            formulario.addWidget(QLabel(etiqueta), fila, columna * 2)
            formulario.addWidget(widget, fila, columna * 2 + 1, 1, columnas * 2 - 1)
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
        self.campo_stock.setValue(float(producto.get("stock", 0) or 0))
        self.campo_ubicacion.setText(producto.get("ubicacion", "") or "")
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
            "stock": self.campo_stock.value(),
            "ubicacion": self.campo_ubicacion.text().strip(),
            "proveedor_id": self.campo_proveedor.currentData(),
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
    """Ingreso de mercancia con lector de codigo de barras, rapido y sin buscar."""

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

        # Buscador inteligente: la lista se muestra aqui debajo, dentro del panel
        self.buscador = BuscadorProductos(self, self.inv, caja_escaneo,
                                          indice=caja_escaneo.count())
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
        nuevo = boton("Registrar producto nuevo (F2)", "aviso")
        nuevo.setMinimumHeight(38)
        nuevo.clicked.connect(lambda: self._nuevo_producto(""))
        columna_datos.addWidget(nuevo)
        columna_datos.addStretch()
        cuerpo.addLayout(columna_datos, 2)

        principal.addLayout(cuerpo, 1)
        QShortcut(QKeySequence("F2"), self, activated=lambda: self._nuevo_producto(""))
        QTimer.singleShot(80, self.entrada.setFocus)

    # ----------------------------------------------------------- escaneo
    def _escanear(self) -> None:
        codigo = self.entrada.text().strip()
        self.entrada.clear()
        if not codigo:
            return
        producto = self.inv.buscar_por_codigo(codigo)
        if producto:
            self.buscador.ocultar()
            self._agregar_linea(producto)
        else:
            if self.buscador.buscar(codigo):
                self._avisar(f"'{codigo}' no es un codigo registrado. "
                             "Elija el producto en la lista de coincidencias.", E.AMBAR)
                self._refrescar()
                return
            respuesta = QMessageBox.question(
                self, "Codigo no registrado",
                f"El codigo {codigo} no existe en el catalogo.\n\n"
                "Desea registrar el producto nuevo con este codigo?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if respuesta == QMessageBox.Yes:
                self._nuevo_producto(codigo)
            else:
                self._avisar(f"Codigo {codigo} ignorado.", E.AMBAR)
        self._refrescar()

    def _producto_elegido(self, producto: dict) -> None:
        """Agrega al ingreso la mercancia del producto elegido en el buscador."""
        self.entrada.clear()
        self._agregar_linea(producto)

    def _agregar_linea(self, producto: dict) -> None:
        """Pide cantidad y costo y anade la linea a la entrada."""
        existente = next((l for l in self.lineas
                          if l["producto_id"] == producto["id"]), None)
        if existente:
            existente["cantidad"] += 1
            self._avisar(f"{producto['nombre']}: cantidad "
                         f"{CONFIG.formatear_numero(existente['cantidad'], 2)}", E.VERDE)
            self._refrescar()
            return
        dialogo = DialogoCantidad(producto, "Cantidad recibida", pedir_costo=True,
                                  parent=self)
        if dialogo.exec() != QDialog.Accepted:
            self._avisar("Linea descartada.", E.AMBAR)
            return
        cantidad, costo = dialogo.valores()
        self.lineas.append({
            "producto_id": producto["id"],
            "codigo_barras": producto["codigo_barras"],
            "descripcion": producto["nombre"],
            "cantidad": cantidad,
            "costo_unitario": costo,
            "stock": producto["stock"],
        })
        self._avisar(f"Agregado: {producto['nombre']} x {cantidad:.2f}", E.VERDE)
        self._refrescar()

    def _avisar(self, texto: str, color: str = None) -> None:
        self.mensaje.setText(texto)
        self.mensaje.setStyleSheet(
            f"color: {color or E.TEXTO_SUAVE}; font-size: 9.5pt; font-weight: 600;")

    def _nuevo_producto(self, codigo: str) -> None:
        from interfaz.inventario_ui import DialogoProducto
        proveedores = self._proveedores()
        dialogo = DialogoProducto(self.inv, self.inv.categorias(), proveedores,
                                  codigo_inicial=codigo, usuario=self.usuario, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            producto = self.inv.obtener(dialogo.producto_id)
            if producto and producto["stock"] > 0:
                self.lineas.append({
                    "producto_id": producto["id"],
                    "codigo_barras": producto["codigo_barras"],
                    "descripcion": producto["nombre"],
                    "cantidad": 0,
                    "costo_unitario": float(producto["costo"]),
                    "stock": float(producto["stock"]),
                })
            self._avisar(f"Producto registrado: {producto['nombre']}", E.VERDE)
            self._refrescar()
            self.cambio.emit()

    def _proveedores(self) -> list:
        from database import BD
        return BD.todos("SELECT id, nombre FROM proveedores ORDER BY nombre")

    def _refrescar(self) -> None:
        filas = []
        for linea in self.lineas:
            filas.append([
                linea["codigo_barras"], linea["descripcion"], linea["cantidad"],
                linea["costo_unitario"],
                linea["cantidad"] * linea["costo_unitario"], linea["stock"],
            ])
        self.tabla.cargar(filas, formato={2: "numero", 3: "moneda", 4: "moneda",
                                          5: "numero"})
        unidades = sum(l["cantidad"] for l in self.lineas)
        valor = sum(l["cantidad"] * l["costo_unitario"] for l in self.lineas)
        self.resumen.setText(
            f"{len(self.lineas)} productos  ·  {CONFIG.formatear_numero(unidades, 2)} unidades"
            f"  ·  {CONFIG.formatear_moneda(valor)}")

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
    """Catalogo, alertas y movimientos."""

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
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(self.combo_categoria, 1)
        filtros.addWidget(self.combo_orden, 1)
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
        historial = boton("Ver historial del producto", "secundario")
        historial.clicked.connect(self.ver_historial_producto)
        eliminar = boton("Eliminar producto", "peligro")
        eliminar.setToolTip("Borra el producto seleccionado. Pide confirmacion.")
        eliminar.clicked.connect(self.eliminar_producto)
        vaciar = boton("Vaciar catalogo de ejemplo", "aviso")
        vaciar.setToolTip("Quita los 17 productos de demostracion, sin tocar los suyos.")
        vaciar.clicked.connect(self.vaciar_ejemplo)
        exportar = boton("Exportar inventario", "secundario")
        exportar.clicked.connect(self.exportar)
        acciones.addWidget(nuevo)
        acciones.addWidget(editar)
        acciones.addWidget(ajuste)
        acciones.addWidget(cambiar_precio)
        acciones.addWidget(historial)
        acciones.addWidget(eliminar)
        acciones.addWidget(vaciar)
        acciones.addStretch()
        acciones.addWidget(exportar)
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
        self.tabs.addTab(pestana_alertas, "Alertas de existencias")

        # --- Pestana: movimientos
        pestana_mov = QWidget()
        caja_mov = QVBoxLayout(pestana_mov)
        caja_mov.setContentsMargins(12, 12, 12, 12)
        filtros_mov = QHBoxLayout()
        self.combo_tipo_mov = QComboBox()
        self.combo_tipo_mov.addItems(["Todos", "ENTRADA", "SALIDA", "AJUSTE",
                                      "DEVOLUCION", "INICIAL"])
        self.combo_tipo_mov.currentIndexChanged.connect(self.refrescar_movimientos)
        self.busqueda_mov = QLineEdit()
        self.busqueda_mov.setPlaceholderText("Buscar producto o referencia...")
        self.busqueda_mov.textChanged.connect(self.refrescar_movimientos)
        filtros_mov.addWidget(QLabel("Tipo de movimiento"))
        filtros_mov.addWidget(self.combo_tipo_mov)
        filtros_mov.addWidget(self.busqueda_mov, 2)
        caja_mov.addLayout(filtros_mov)
        self.tabla_mov = Tabla(["Fecha", "Producto", "Codigo", "Tipo", "Cantidad",
                                "Saldo", "Referencia", "Usuario"])
        caja_mov.addWidget(self.tabla_mov)
        self.tabs.addTab(pestana_mov, "Movimientos")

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
        ordenes = {"Ordenar por nombre": "nombre", "Ordenar por codigo": "barras",
                   "Ordenar por marca": "marca", "Ordenar por categoria": "categoria",
                   "Ordenar por existencia": "stock", "Ordenar por precio": "precio"}
        productos = self.inv.listar(filtro=self.busqueda.text().strip(),
                                    categoria=self.combo_categoria.currentText(),
                                    orden=ordenes.get(self.combo_orden.currentText(), "nombre"))
        filas = []
        for producto in productos:
            utilidad = float(producto["precio_venta"]) - float(producto["costo"])
            margen = (utilidad / float(producto["precio_venta"]) * 100.0
                      if float(producto["precio_venta"]) else 0.0)
            filas.append([
                producto["codigo_barras"], producto["nombre"], producto["categoria"],
                producto["marca"], producto["stock"], producto["stock_minimo"],
                producto["costo"], producto["precio_venta"],
                f"{CONFIG.formatear_moneda(utilidad)}  ({CONFIG.formatear_numero(margen, 1)} %)",
                producto["ubicacion"] or "",
            ])
        self._ids = [p["id"] for p in productos]

        def color_stock(valor, fila):
            minimo = float(fila[5] or 0)
            actual = float(valor or 0)
            if actual <= 0:
                return (E.ROJO, True)
            if actual <= minimo:
                return (E.AMBAR, True)
            return None

        self.tabla.cargar(filas, formato={4: "numero", 5: "numero", 6: "moneda",
                                          7: "moneda"},
                          colorear={4: color_stock})
        unidades = sum(float(p["stock"]) for p in productos)
        valor_costo = sum(float(p["stock"]) * float(p["costo"]) for p in productos)
        valor_venta = sum(float(p["stock"]) * float(p["precio_venta"]) for p in productos)
        self.pie_stock.setText(
            f"{len(productos)} productos  ·  {CONFIG.formatear_numero(unidades, 2)} unidades  ·  "
            f"valor al costo {CONFIG.formatear_moneda(valor_costo)}  ·  "
            f"valor a la venta {CONFIG.formatear_moneda(valor_venta)}")

    def refrescar_alertas(self) -> None:
        bajas = self.inv.stock_bajo()
        filas = [[p["codigo_barras"], p["nombre"], p["stock"], p["stock_minimo"],
                  max(float(p["stock_minimo"]) * 2 - float(p["stock"]), 0),
                  p.get("proveedor_nombre") or ""] for p in bajas]
        self._ids_bajas = [p["id"] for p in bajas]
        self.tabla_bajas.cargar(filas, formato={2: "numero", 3: "numero", 4: "numero"})
        agotados = self.inv.agotados()
        filas_ago = [[p["codigo_barras"], p["nombre"], p["categoria"], p["stock_minimo"],
                      p["costo"], p["precio_venta"]] for p in agotados]
        self._ids_agotados = [p["id"] for p in agotados]
        self.tabla_agotados.cargar(filas_ago, formato={3: "numero", 4: "moneda",
                                                      5: "moneda"})

    def refrescar_movimientos(self) -> None:
        movimientos = self.inv.movimientos(tipo=self.combo_tipo_mov.currentText(), limite=400)
        buscado = self.busqueda_mov.text().strip().lower()
        if buscado:
            movimientos = [m for m in movimientos
                           if buscado in (m["producto"] or "").lower()
                           or buscado in (m["referencia"] or "").lower()]
        filas = [[fecha_legible(m["fecha"]), m["producto"], m["codigo_barras"], m["tipo"],
                  m["cantidad"], m["saldo"], m["referencia"], m["usuario"]]
                 for m in movimientos]

        def color_tipo(valor, fila):
            if valor in ("ENTRADA", "INICIAL", "DEVOLUCION"):
                return E.VERDE
            if valor == "SALIDA":
                return E.ROJO
            if valor == "AJUSTE":
                return E.AMBAR
            return None

        self.tabla_mov.cargar(filas, formato={4: "numero", 5: "numero"},
                              colorear={3: color_tipo})

    # -------------------------------------------------------------- acciones
    def producto_seleccionado(self) -> dict:
        fila = self.tabla.currentRow()
        if fila < 0 or not hasattr(self, "_ids") or fila >= len(self._ids):
            return None
        return self.inv.obtener(self._ids[fila])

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

    def eliminar_producto(self) -> None:
        """Borra el producto seleccionado, avisando si tiene historial."""
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione en la lista el producto que desea eliminar.")
            return
        tiene_historial = bool(self.inv.tiene_historial(producto["id"]))
        if tiene_historial:
            mensaje = (
                f"'{producto['nombre']}' ya tiene ventas o compras registradas.\n\n"
                "Para no danar las facturas anteriores, el sistema lo ocultara del "
                "catalogo, la facturacion y el buscador, pero conservara su historial.\n\n"
                "Desea continuar?")
        else:
            mensaje = (f"Se borrara definitivamente '{producto['nombre']}' del catalogo.\n\n"
                       "Desea continuar?")
        if not confirmar(self, mensaje, "Eliminar producto"):
            return
        try:
            self.inv.eliminar_producto(producto["id"])
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        from database import BD
        BD.ejecutar(
            "INSERT INTO historial(fecha, usuario, accion, modulo, detalle) "
            "VALUES(datetime('now','localtime'),?,?,?,?)",
            (self.usuario, "Eliminacion de producto", "INVENTARIO",
             f"{producto['codigo_barras']} {producto['nombre']}"))
        self.refrescar()
        aviso(self, f"Producto '{producto['nombre']}' "
                    + ("ocultado del catalogo (conserva su historial)."
                       if tiene_historial else "eliminado del catalogo."))

    def vaciar_ejemplo(self) -> None:
        """Borra de una sola vez los productos de demostracion."""
        ejemplos = [p for p in self.inv.listar(solo_activos=False)
                    if (p["codigo_barras"] or "").startswith("7702001")]
        if not ejemplos:
            aviso(self, "No quedan productos de ejemplo en el catalogo.")
            return
        detalle = "\n".join(f"  ·  {p['nombre']}" for p in ejemplos[:8])
        if len(ejemplos) > 8:
            detalle += f"\n  ·  ... y {len(ejemplos) - 8} mas"
        if not confirmar(
                self,
                f"Se quitaran {len(ejemplos)} productos de DEMOSTRACION del catalogo:\n\n"
                f"{detalle}\n\n"
                "Los productos que usted haya registrado NO se tocan.\n\n"
                "Desea continuar?", "Vaciar catalogo de ejemplo"):
            return
        # Se guardan los identificadores y si tienen historial ANTES de borrar,
        # porque la lista cambia a medida que se eliminan productos.
        plan = [(x["id"], self.inv.tiene_historial(x["id"])) for x in ejemplos]
        borrados = 0
        ocultados = 0
        fallidos = 0
        for producto_id, tiene in plan:
            try:
                self.inv.eliminar_producto(producto_id)
                if tiene:
                    ocultados += 1
                else:
                    borrados += 1
            except Exception:  # noqa: BLE001
                fallidos += 1
        from database import BD
        BD.ejecutar(
            "INSERT INTO historial(fecha, usuario, accion, modulo, detalle) "
            "VALUES(datetime('now','localtime'),?,?,?,?)",
            (self.usuario, "Vaciado de catalogo de ejemplo", "INVENTARIO",
             f"{borrados} borrados y {ocultados} ocultados"))
        self.refrescar()
        mensaje = (f"Catalogo de ejemplo vaciado.\n\n"
                   f"Productos eliminados: {borrados}\n"
                   f"Productos ocultados por tener historial: {ocultados}\n"
                   + (f"No se pudieron tratar: {fallidos}\n" if fallidos else "")
                   + "\nYa puede cargar su catalogo real con "
                     "'Registrar producto nuevo'.")
        aviso(self, mensaje)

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
        motivo = ""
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
        try:
            self.inv.guardar_producto(datos, producto["id"])
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        self.refrescar()

    def ver_historial_producto(self) -> None:
        producto = self.producto_seleccionado()
        if not producto:
            aviso(self, "Seleccione un producto.")
            return
        DialogoHistorialProducto(self.inv, producto, parent=self).exec()

    def actualizar_proveedores(self) -> None:
        self.refrescar()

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
        self.setWindowTitle(f"Historial de movimientos - {producto['nombre']}")
        self.resize(940, 580)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 14, 16, 14)

        titulo = QLabel(producto["nombre"])
        titulo.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(titulo)
        detalle = QLabel(
            f"Codigo de barras: {producto['codigo_barras']}  ·  "
            f"Existencia actual: {CONFIG.formatear_numero(producto['stock'], 2)} "
            f"{producto.get('unidad', '')}  ·  Costo: "
            f"{CONFIG.formatear_moneda(producto['costo'])}  ·  Precio: "
            f"{CONFIG.formatear_moneda(producto['precio_venta'])}")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        caja.addWidget(detalle)
        caja.addSpacing(8)

        movimientos = self.inv.movimientos(producto_id=producto["id"], limite=1000)
        tabla = Tabla(["Fecha", "Tipo", "Cantidad", "Saldo", "Referencia", "Origen",
                       "Usuario", "Observacion"])
        filas = [[fecha_legible(m["fecha"]), m["tipo"], m["cantidad"], m["saldo"],
                  m["referencia"], m["origen"], m["usuario"], m["observacion"]]
                 for m in movimientos]
        tabla.cargar(filas, formato={2: "numero", 3: "numero"})
        caja.addWidget(tabla)

        entradas = sum(float(m["cantidad"]) for m in movimientos if float(m["cantidad"]) > 0)
        salidas = sum(-float(m["cantidad"]) for m in movimientos if float(m["cantidad"]) < 0)
        pie = QLabel(f"Total ingresado: {CONFIG.formatear_numero(entradas, 2)}  ·  "
                     f"Total retirado: {CONFIG.formatear_numero(salidas, 2)}  ·  "
                     f"Movimientos registrados: {len(movimientos)}")
        pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        caja.addWidget(pie)

        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(self.accept)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(cerrar)
        caja.addLayout(fila)
