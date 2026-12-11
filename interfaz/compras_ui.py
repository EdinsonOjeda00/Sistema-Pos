# -*- coding: utf-8 -*-
"""Modulo de compras: la mercancia entra escaneando el codigo de barras."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFormLayout,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.buscador import BuscadorProductos
from interfaz.comunes import (Tabla, aviso, boton, campo, confirmar, error,
                              titulo_seccion)
from interfaz.inventario_ui import DialogoCantidad, DialogoProducto
from servicios import ErrorDatos, ErrorStock, fecha_legible


class DialogoProveedor(QDialog):
    """Registro y edicion de proveedores."""

    def __init__(self, terceros, proveedor: dict = None, parent=None):
        super().__init__(parent)
        self.terceros = terceros
        self.proveedor = proveedor
        self.setWindowTitle("Editar proveedor" if proveedor else "Registrar proveedor")
        self.setMinimumWidth(560)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(20, 18, 20, 18)
        caja.setSpacing(10)

        formulario = QFormLayout()
        formulario.setSpacing(9)
        self.campo_nombre = QLineEdit()
        self.combo_tipo_id = QComboBox()
        self.combo_tipo_id.addItems(["NIT", "CC", "CE", "Pasaporte"])
        self.campo_identificacion = QLineEdit()
        self.campo_contacto = QLineEdit()
        self.campo_telefono = QLineEdit()
        self.campo_correo = QLineEdit()
        self.campo_direccion = QLineEdit()
        self.campo_ciudad = QLineEdit()
        self.campo_regimen = QLineEdit()
        self.combo_condiciones = QComboBox()
        self.combo_condiciones.addItems(["Contado", "Credito 15 dias", "Credito 30 dias",
                                         "Credito 60 dias", "Otro"])
        self.spin_dias = QSpinBox()
        self.spin_dias.setRange(0, 365)
        self.spin_dias.setSuffix(" dias")
        self.campo_notas = QLineEdit()
        for etiqueta, widget in (("Nombre o razon social *", self.campo_nombre),
                                 ("Tipo identificacion", self.combo_tipo_id),
                                 ("Identificacion / NIT", self.campo_identificacion),
                                 ("Persona de contacto", self.campo_contacto),
                                 ("Telefono", self.campo_telefono),
                                 ("Correo electronico", self.campo_correo),
                                 ("Direccion", self.campo_direccion),
                                 ("Ciudad", self.campo_ciudad),
                                 ("Regimen tributario", self.campo_regimen),
                                 ("Condiciones de pago", self.combo_condiciones),
                                 ("Dias de credito", self.spin_dias),
                                 ("Notas", self.campo_notas)):
            formulario.addRow(etiqueta, widget)
        caja.addLayout(formulario)

        if proveedor:
            self.campo_nombre.setText(proveedor.get("nombre", ""))
            self.combo_tipo_id.setCurrentText(proveedor.get("tipo_identificacion", "NIT") or "NIT")
            self.campo_identificacion.setText(proveedor.get("identificacion", "") or "")
            self.campo_contacto.setText(proveedor.get("contacto", "") or "")
            self.campo_telefono.setText(proveedor.get("telefono", "") or "")
            self.campo_correo.setText(proveedor.get("correo", "") or "")
            self.campo_direccion.setText(proveedor.get("direccion", "") or "")
            self.campo_ciudad.setText(proveedor.get("ciudad", "") or "")
            self.campo_regimen.setText(proveedor.get("regimen", "") or "")
            self.combo_condiciones.setCurrentText(proveedor.get("condiciones_pago", "Contado") or "Contado")
            self.spin_dias.setValue(int(proveedor.get("dias_credito") or 0))
            self.campo_notas.setText(proveedor.get("notas", "") or "")

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        guardar = boton("Guardar proveedor", "exito")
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
            "contacto": self.campo_contacto.text().strip(),
            "telefono": self.campo_telefono.text().strip(),
            "correo": self.campo_correo.text().strip(),
            "direccion": self.campo_direccion.text().strip(),
            "ciudad": self.campo_ciudad.text().strip(),
            "regimen": self.campo_regimen.text().strip(),
            "condiciones_pago": self.combo_condiciones.currentText(),
            "dias_credito": self.spin_dias.value(),
            "notas": self.campo_notas.text().strip(),
        }
        try:
            self.proveedor_id = self.terceros.guardar_proveedor(
                datos, self.proveedor["id"] if self.proveedor else None)
        except ErrorDatos as fallo:
            error(self, str(fallo))
            return
        self.accept()


class DialogoRecepcionCompra(QDialog):
    """Recepcion de mercancia de un proveedor escaneando codigos de barras."""

    def __init__(self, compras, inventario, terceros, usuario: str, parent=None):
        super().__init__(parent)
        self.compras = compras
        self.inv = inventario
        self.terceros = terceros
        self.usuario = usuario
        self.lineas: list = []
        self.setWindowTitle("Registrar compra y recibir mercancia")
        self.resize(1080, 680)
        self.setStyleSheet(E.HOJA)
        self._construir()
        self._refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(16, 14, 16, 14)
        principal.setSpacing(10)

        datos = QFrame()
        datos.setObjectName("tarjeta")
        caja_datos = QHBoxLayout(datos)
        caja_datos.setContentsMargins(14, 12, 14, 12)
        caja_datos.setSpacing(12)

        self.combo_proveedor = QComboBox()
        self.combo_proveedor.setEditable(True)
        self.combo_proveedor.setMinimumWidth(280)
        proveedores = self.terceros.listar_proveedores()
        self.combo_proveedor.addItem("Seleccione el proveedor", None)
        for proveedor in proveedores:
            self.combo_proveedor.addItem(proveedor["nombre"], proveedor["id"])
        nuevo = boton("Proveedor nuevo", "secundario")
        nuevo.clicked.connect(self._nuevo_proveedor)

        self.campo_factura = QLineEdit()
        self.campo_factura.setPlaceholderText("No. de factura del proveedor")
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDate(__import__("PySide6.QtCore", fromlist=["QDate"]).QDate.currentDate())
        self.combo_tipo = QComboBox()
        self.combo_tipo.addItems(["Compra", "Orden"])
        self.combo_pago = QComboBox()
        self.combo_pago.addItems(["Efectivo", "Transferencia", "Credito", "Otro"])
        self.campo_observaciones = QLineEdit()
        self.campo_observaciones.setPlaceholderText("Observaciones")

        caja_datos.addWidget(campo("Tipo", self.combo_tipo))
        caja_datos.addWidget(campo("Proveedor *", self.combo_proveedor), 2)
        caja_datos.addWidget(nuevo)
        caja_datos.addWidget(campo("Factura del proveedor", self.campo_factura), 1)
        caja_datos.addWidget(campo("Fecha de compra", self.fecha))
        caja_datos.addWidget(campo("Forma de pago", self.combo_pago))
        caja_datos.addWidget(campo("Observaciones", self.campo_observaciones), 2)
        principal.addWidget(datos)

        escaneo = QFrame()
        escaneo.setObjectName("franja")
        caja_escaneo = QVBoxLayout(escaneo)
        caja_escaneo.setContentsMargins(16, 12, 16, 12)
        titulo = QLabel("Escanee el codigo de barras de cada producto recibido")
        titulo.setObjectName("seccionTitulo")
        caja_escaneo.addWidget(titulo)
        self.entrada = QLineEdit()
        self.entrada.setObjectName("escaner")
        self.entrada.setPlaceholderText("Codigo de barras  →  Enter")
        self.entrada.returnPressed.connect(self._escanear)
        caja_escaneo.addWidget(self.entrada)

        # Buscador inteligente por codigo o por nombre
        self.buscador = BuscadorProductos(self.window(), self.inv)
        self.buscador.elegido.connect(self._producto_elegido)
        self.buscador.instalar_en(self.entrada, minimo=1)

        self.mensaje = QLabel("Cada escaneo pide la cantidad y el costo unitario. "
                              "Tambien puede escribir el nombre y elegirlo de la lista.")
        self.mensaje.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        caja_escaneo.addWidget(self.mensaje)
        principal.addWidget(escaneo)

        self.tabla = Tabla(["Codigo", "Producto", "Cantidad", "Costo unitario",
                            "Total", "Existencia actual"])
        self.tabla.cellDoubleClicked.connect(self._editar)
        principal.addWidget(self.tabla, 1)

        pie = QHBoxLayout()
        quitar = boton("Quitar linea", "secundario")
        quitar.clicked.connect(self._quitar)
        editar = boton("Editar linea", "secundario")
        editar.clicked.connect(lambda: self._editar(self.tabla.currentRow(), 0))
        nuevo_producto = boton("Registrar producto nuevo (F2)", "aviso")
        nuevo_producto.clicked.connect(lambda: self._nuevo_producto(""))
        pie.addWidget(editar)
        pie.addWidget(quitar)
        pie.addWidget(nuevo_producto)
        pie.addStretch()
        self.resumen = QLabel()
        self.resumen.setStyleSheet(f"color: {E.AZUL}; font-size: 12pt; font-weight: 700;")
        pie.addWidget(self.resumen)
        principal.addLayout(pie)

        acciones = QHBoxLayout()
        acciones.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        recibir = boton("Recibir mercancia y actualizar inventario", "exito")
        recibir.setMinimumHeight(42)
        recibir.clicked.connect(self._recibir)
        acciones.addWidget(cancelar)
        acciones.addWidget(recibir)
        principal.addLayout(acciones)
        QTimer.singleShot(80, self.entrada.setFocus)

    def _nuevo_proveedor(self) -> None:
        dialogo = DialogoProveedor(self.terceros, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            proveedor = self.terceros.obtener_proveedor(dialogo.proveedor_id)
            self.combo_proveedor.addItem(proveedor["nombre"], proveedor["id"])
            self.combo_proveedor.setCurrentIndex(self.combo_proveedor.count() - 1)

    def _nuevo_producto(self, codigo: str) -> None:
        dialogo = DialogoProducto(self.inv, self.inv.categorias(),
                                  self.terceros.listar_proveedores(),
                                  codigo_inicial=codigo, usuario=self.usuario, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.entrada.setText(codigo)
            self._escanear()

    def _producto_elegido(self, producto: dict) -> None:
        """Agrega la mercancia del producto elegido en el buscador."""
        self.entrada.clear()
        self._agregar_linea(producto)

    def _agregar_linea(self, producto: dict) -> None:
        dialogo = DialogoCantidad(producto, "Cantidad y costo recibido", pedir_costo=True,
                                  parent=self)
        if dialogo.exec() != QDialog.Accepted:
            return
        cantidad, costo = dialogo.valores()
        existente = next((l for l in self.lineas
                          if l["producto_id"] == producto["id"]), None)
        if existente:
            existente["cantidad"] += cantidad
            existente["costo_unitario"] = costo
        else:
            self.lineas.append({
                "producto_id": producto["id"],
                "codigo_barras": producto["codigo_barras"],
                "descripcion": producto["nombre"],
                "cantidad": cantidad,
                "costo_unitario": costo,
                "stock": float(producto["stock"]),
            })
        self.mensaje.setText(f"{producto['nombre']}: {cantidad:.2f} recibido(s)")
        self.mensaje.setStyleSheet(f"color: {E.VERDE}; font-size: 9.5pt; font-weight: 600;")
        self._refrescar()

    def _escanear(self) -> None:
        codigo = self.entrada.text().strip()
        self.entrada.clear()
        if not codigo:
            return
        producto = self.inv.buscar_por_codigo(codigo)
        if self.buscador.buscar(codigo):
            self.mensaje.setText(f"'{codigo}' no es un codigo registrado. "
                                 "Elija el producto en la lista.")
            self.mensaje.setStyleSheet(
                f"color: {E.AMBAR}; font-size: 9.5pt; font-weight: 600;")
            return
        respuesta = QMessageBox.question(
            self, "Codigo no registrado",
            f"El codigo {codigo} no existe. Desea registrar el producto nuevo?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if respuesta == QMessageBox.Yes:
            self._nuevo_producto(codigo)

    def _refrescar(self) -> None:
        filas = [[l["codigo_barras"], l["descripcion"], l["cantidad"], l["costo_unitario"],
                  l["cantidad"] * l["costo_unitario"], l["stock"]] for l in self.lineas]
        self.tabla.cargar(filas, formato={2: "numero", 3: "moneda", 4: "moneda",
                                          5: "numero"})
        total = sum(l["cantidad"] * l["costo_unitario"] for l in self.lineas)
        unidades = sum(l["cantidad"] for l in self.lineas)
        self.resumen.setText(f"{len(self.lineas)} productos  ·  "
                             f"{CONFIG.formatear_numero(unidades, 2)} unidades  ·  "
                             f"Total {CONFIG.formatear_moneda(total)}")

    def _editar(self, fila: int, columna: int) -> None:
        if fila < 0 or fila >= len(self.lineas):
            return
        linea = self.lineas[fila]
        producto = self.inv.obtener(linea["producto_id"])
        dialogo = DialogoCantidad(producto, "Editar linea", pedir_costo=True,
                                  cantidad_inicial=linea["cantidad"], parent=self)
        if dialogo.exec() == QDialog.Accepted:
            cantidad, costo = dialogo.valores()
            linea["cantidad"] = cantidad
            linea["costo_unitario"] = costo
            self._refrescar()

    def _quitar(self) -> None:
        fila = self.tabla.currentRow()
        if 0 <= fila < len(self.lineas):
            self.lineas.pop(fila)
            self._refrescar()

    def _recibir(self) -> None:
        proveedor_id = self.combo_proveedor.currentData()
        if not proveedor_id:
            aviso(self, "Seleccione el proveedor de la compra.")
            return
        if not self.lineas:
            aviso(self, "Escanee al menos un producto recibido.")
            return
        proveedor = self.terceros.obtener_proveedor(proveedor_id)
        tipo = self.combo_tipo.currentText()
        datos = {
            "tipo": tipo,
            "proveedor_id": proveedor_id,
            "proveedor_nombre": proveedor["nombre"],
            "factura_proveedor": self.campo_factura.text().strip(),
            "fecha": self.fecha.date().toString("yyyy-MM-dd") + " " +
                     datetime.now().strftime("%H:%M:%S"),
            "forma_pago": self.combo_pago.currentText(),
            "observaciones": self.campo_observaciones.text().strip(),
        }
        aviso_txt = ("Se registrara la orden de compra en estado Pendiente (sin afectar stock aun)."
                     if tipo == "Orden"
                     else "Se ingresara la mercancia al inventario y se registrara la compra.")
        if not confirmar(self, aviso_txt + " Desea continuar?"):
            return
        try:
            resultado = self.compras.guardar_compra(datos, self.lineas, self.usuario)
        except (ErrorDatos, ErrorStock) as fallo:
            error(self, str(fallo))
            return
        aviso(self, f"{tipo} {resultado['numero']} registrada ({resultado['estado']}).\n"
                    f"Total: {CONFIG.formatear_moneda(resultado['total'])}")
        self.accept()


class PanelCompras(QWidget):
    """Historial de compras e ingreso de mercancia."""

    cambio = Signal()

    def __init__(self, compras, inventario, terceros, usuario: str, parent=None):
        super().__init__(parent)
        self.compras = compras
        self.inv = inventario
        self.terceros = terceros
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por numero, proveedor o factura...")
        self.busqueda.textChanged.connect(self.refrescar)
        nueva = boton("Registrar compra / recibir mercancia (F2)")
        nueva.clicked.connect(self.nueva_compra)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(nueva)
        principal.addLayout(filtros)

        self.tabla = Tabla(["Numero", "Tipo", "Fecha", "Proveedor", "Factura proveedor",
                            "Subtotal", "Impuesto", "Total", "Forma de pago", "Estado", "Usuario"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_detalle())
        principal.addWidget(self.tabla, 1)

        pie = QHBoxLayout()
        detalle = boton("Ver detalle", "secundario")
        detalle.clicked.connect(self.ver_detalle)
        recibir_orden = boton("Recibir orden pendiente", "exito")
        recibir_orden.clicked.connect(self.recibir_orden_pendiente)
        proveedores = boton("Administrar proveedores", "secundario")
        proveedores.clicked.connect(self.abrir_proveedores)
        exportar = boton("Exportar compras", "secundario")
        exportar.clicked.connect(self.exportar)
        pie.addWidget(detalle)
        pie.addWidget(recibir_orden)
        pie.addWidget(proveedores)
        pie.addStretch()
        pie.addWidget(exportar)
        principal.addLayout(pie)

        self.etiqueta_total = QLabel()
        self.etiqueta_total.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.etiqueta_total)

    def refrescar(self) -> None:
        compras = self.compras.listar(filtro=self.busqueda.text().strip())
        self._ids = [c["id"] for c in compras]
        filas = [[c["numero"], c.get("tipo", "Compra"), fecha_legible(c["fecha"]),
                  c["proveedor_nombre"], c["factura_proveedor"], c["subtotal"],
                  c["impuesto_valor"], c["total"], c["forma_pago"],
                  c.get("estado", "Recibida"), c["usuario"]] for c in compras]
        self.tabla.cargar(filas, formato={5: "moneda", 6: "moneda", 7: "moneda"})
        total = sum(float(c["total"]) for c in compras)
        self.etiqueta_total.setText(f"{len(compras)} registros  ·  Total "
                                    f"{CONFIG.formatear_moneda(total)}")

    def recibir_orden_pendiente(self) -> None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            aviso(self, "Seleccione una orden de compra pendiente.")
            return
        compra = self.compras.obtener(self._ids[fila])
        if compra.get("estado") == "Recibida":
            aviso(self, "Esta compra ya fue recibida en inventario.")
            return
        from interfaz.comunes import pregunta_texto
        fac = pregunta_texto(self, "Recibir orden de compra",
                             f"Numero de factura del proveedor para {compra['numero']} (opcional):")
        try:
            self.compras.recibir_orden(compra["id"], self.usuario, fac or "")
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.refrescar()
        self.cambio.emit()
        aviso(self, f"Orden {compra['numero']} recibida. Existencias y costos actualizados.")

    def nueva_compra(self) -> None:
        dialogo = DialogoRecepcionCompra(self.compras, self.inv, self.terceros,
                                         self.usuario, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()
            self.cambio.emit()

    def ver_detalle(self) -> None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            aviso(self, "Seleccione una compra de la lista.")
            return
        compra = self.compras.obtener(self._ids[fila])
        DialogoDetalleCompra(compra, parent=self).exec()

    def abrir_proveedores(self) -> None:
        DialogoProveedor(self.terceros, parent=self).exec()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        compras = self.compras.listar()
        DialogoExportar(self, "Compras realizadas",
                        ["Numero", "Fecha", "Proveedor", "Factura proveedor", "Subtotal",
                         "Impuesto", "Total", "Forma de pago"],
                        [[c["numero"], fecha_legible(c["fecha"]), c["proveedor_nombre"],
                          c["factura_proveedor"], c["subtotal"], c["impuesto_valor"],
                          c["total"], c["forma_pago"]] for c in compras],
                        subtitulo="Historial de compras registradas",
                        totales={"Total comprado":
                                 sum(float(c["total"]) for c in compras)}).exec()


class DialogoDetalleCompra(QDialog):
    """Detalle de una compra registrada."""

    def __init__(self, compra: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Compra {compra['numero']}")
        self.resize(880, 560)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 14, 16, 14)

        titulo = QLabel(f"Compra {compra['numero']}")
        titulo.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(titulo)
        detalle = QLabel(
            f"Proveedor: {compra['proveedor_nombre']}  ·  "
            f"Factura del proveedor: {compra['factura_proveedor'] or '-'}  ·  "
            f"Fecha: {fecha_legible(compra['fecha'])}  ·  "
            f"Forma de pago: {compra['forma_pago']}")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        detalle.setWordWrap(True)
        caja.addWidget(detalle)
        caja.addSpacing(8)

        tabla = Tabla(["Codigo", "Producto", "Cantidad", "Costo unitario", "Total"])
        filas = [[d["codigo_barras"], d["descripcion"], d["cantidad"],
                  d["costo_unitario"], d["total"]] for d in compra["detalle"]]
        tabla.cargar(filas, formato={2: "numero", 3: "moneda", 4: "moneda"})
        caja.addWidget(tabla)

        resumen = QLabel(f"Subtotal: {CONFIG.formatear_moneda(compra['subtotal'])}  ·  "
                         f"Impuesto: {CONFIG.formatear_moneda(compra['impuesto_valor'])}  ·  "
                         f"Total: {CONFIG.formatear_moneda(compra['total'])}")
        resumen.setStyleSheet(f"font-size: 11pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(resumen)

        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(self.accept)
        pie = QHBoxLayout()
        pie.addStretch()
        pie.addWidget(cerrar)
        caja.addLayout(pie)
