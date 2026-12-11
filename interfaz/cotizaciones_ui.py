# -*- coding: utf-8 -*-
"""Modulo de Cotizaciones (MOD-007): creacion, PDF, estados y conversion a venta."""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFormLayout,
                               QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QPlainTextEdit, QTableWidgetItem, QVBoxLayout, QWidget)

from aplicacion.servicios.servicio_cotizaciones import (ESTADOS_COTIZACION,
                                                        ServicioCotizaciones)
from config import CONFIG
from interfaz import estilo as E
from interfaz.buscador import BuscadorProductos
from interfaz.comunes import (Tabla, aviso, boton, campo, confirmar, error,
                              titulo_seccion)
from interfaz.facturacion_ui import (DialogoBuscarProducto, DialogoCliente,
                                     DialogoVistaPrevia)
from servicios import ErrorDatos, ErrorStock, fecha_legible


class DialogoCotizacion(QDialog):
    """Creacion y edicion de cotizaciones comerciales."""

    def __init__(self, servicio: ServicioCotizaciones, inventario, terceros,
                 usuario: str, cotizacion: dict = None, parent=None):
        super().__init__(parent)
        self.svc = servicio
        self.inv = inventario
        self.terceros = terceros
        self.usuario = usuario
        self.cotizacion = cotizacion
        self.lineas: list = []
        self.setWindowTitle(
            f"Editar cotizacion {cotizacion['numero']}" if cotizacion
            else "Nueva cotizacion comercial")
        self.resize(1120, 720)
        self.setStyleSheet(E.HOJA)
        self._construir()
        if cotizacion:
            self._cargar(cotizacion)

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(16, 14, 16, 14)
        principal.setSpacing(10)

        cab = QFrame()
        cab.setObjectName("tarjeta")
        form_cab = QHBoxLayout(cab)
        form_cab.setContentsMargins(12, 10, 12, 10)
        form_cab.setSpacing(12)

        self.combo_cliente = QComboBox()
        self.clientes = self.terceros.listar_clientes(solo_activos=True)
        for c in self.clientes:
            self.combo_cliente.addItem(
                f"{c['nombre']}" + (f" ({c['identificacion']})" if c.get("identificacion") else ""),
                c["id"])
        btn_cli = boton("+", "secundario")
        btn_cli.setFixedWidth(36)
        btn_cli.setToolTip("Registrar cliente nuevo")
        btn_cli.clicked.connect(self._nuevo_cliente)

        cli_box = QHBoxLayout()
        cli_box.addWidget(self.combo_cliente, 1)
        cli_box.addWidget(btn_cli)

        self.fecha = QDateEdit(QDate.currentDate())
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")

        self.vencimiento = QDateEdit(QDate.currentDate().addDays(15))
        self.vencimiento.setCalendarPopup(True)
        self.vencimiento.setDisplayFormat("dd/MM/yyyy")

        self.combo_estado = QComboBox()
        for st in ("Borrador", "Pendiente", "Enviada", "Aceptada", "Rechazada"):
            self.combo_estado.addItem(st)
        self.combo_estado.setCurrentText("Pendiente")

        self.spin_dto_global = QDoubleSpinBox()
        self.spin_dto_global.setRange(0, CONFIG.flotante("descuento_maximo", 100.0))
        self.spin_dto_global.setDecimals(2)
        self.spin_dto_global.setSuffix(" %")
        self.spin_dto_global.valueChanged.connect(self._recalcular)

        w_cli = QWidget()
        w_cli.setLayout(cli_box)
        form_cab.addWidget(campo("Cliente *", w_cli), 3)
        form_cab.addWidget(campo("Fecha", self.fecha), 1)
        form_cab.addWidget(campo("Valida hasta", self.vencimiento), 1)
        form_cab.addWidget(campo("Estado", self.combo_estado), 1)
        form_cab.addWidget(campo("Dto. global", self.spin_dto_global), 1)
        principal.addWidget(cab)

        # Buscador / escaner de productos
        fila_scan = QHBoxLayout()
        self.entrada_prod = QLineEdit()
        self.entrada_prod.setObjectName("escaner")
        self.entrada_prod.setPlaceholderText(
            "Escanee codigo de barras o escriba nombre del producto y pulse Enter...")
        self.entrada_prod.returnPressed.connect(self._agregar_por_codigo)
        self.buscador = BuscadorProductos(
            self.inv, self.entrada_prod, self._agregar_producto,
            permitir_sin_stock=True)
        btn_buscar = boton("Buscar en catalogo", "secundario")
        btn_buscar.clicked.connect(self._buscar_dialogo)
        btn_quitar = boton("Quitar linea", "peligro")
        btn_quitar.clicked.connect(self._quitar_linea)
        fila_scan.addWidget(self.entrada_prod, 4)
        fila_scan.addWidget(btn_buscar)
        fila_scan.addWidget(btn_quitar)
        principal.addLayout(fila_scan)

        self.tabla = Tabla(["Codigo", "Producto / Servicio", "Cant.", "Precio unit.",
                            "Dto. %", "Imp. %", "Subtotal", "Impuesto", "Total"])
        self.tabla.cellDoubleClicked.connect(self._editar_linea)
        principal.addWidget(self.tabla, 1)

        pie_datos = QHBoxLayout()
        self.campo_condiciones = QPlainTextEdit()
        self.campo_condiciones.setMaximumHeight(72)
        self.campo_condiciones.setPlainText(
            "Precios sujetos a vigencia de la cotizacion. Forma de pago acordada.")
        self.campo_obs = QPlainTextEdit()
        self.campo_obs.setMaximumHeight(72)
        pie_datos.addWidget(campo("Condiciones comerciales", self.campo_condiciones), 1)
        pie_datos.addWidget(campo("Observaciones", self.campo_obs), 1)

        resumen_frame = QFrame()
        resumen_frame.setObjectName("tarjeta")
        resumen_frame.setMinimumWidth(320)
        caja_res = QFormLayout(resumen_frame)
        self.lbl_sub = QLabel("$ 0")
        self.lbl_dto = QLabel("$ 0")
        self.lbl_imp = QLabel("$ 0")
        self.lbl_tot = QLabel("$ 0")
        self.lbl_tot.setStyleSheet(f"font-size: 14pt; font-weight: 800; color: {E.AZUL};")
        caja_res.addRow("Subtotal:", self.lbl_sub)
        caja_res.addRow("Descuento:", self.lbl_dto)
        caja_res.addRow("Impuestos:", self.lbl_imp)
        caja_res.addRow("TOTAL:", self.lbl_tot)
        pie_datos.addWidget(resumen_frame)
        principal.addLayout(pie_datos)

        botones = QHBoxLayout()
        botones.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        guardar = boton("Guardar cotizacion", "exito")
        guardar.clicked.connect(self._guardar)
        botones.addWidget(cancelar)
        botones.addWidget(guardar)
        principal.addLayout(botones)

    def _nuevo_cliente(self) -> None:
        dlg = DialogoCliente(self.terceros, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.clientes = self.terceros.listar_clientes(solo_activos=True)
            self.combo_cliente.clear()
            for c in self.clientes:
                self.combo_cliente.addItem(
                    f"{c['nombre']}" + (f" ({c['identificacion']})" if c.get("identificacion") else ""),
                    c["id"])
            idx = self.combo_cliente.findData(dlg.cliente_id)
            if idx >= 0:
                self.combo_cliente.setCurrentIndex(idx)

    def _cargar(self, cot: dict) -> None:
        if cot.get("cliente_id"):
            idx = self.combo_cliente.findData(cot["cliente_id"])
            if idx >= 0:
                self.combo_cliente.setCurrentIndex(idx)
        qd = QDate.fromString(str(cot.get("fecha", ""))[:10], "yyyy-MM-dd")
        if qd.isValid():
            self.fecha.setDate(qd)
        qv = QDate.fromString(str(cot.get("fecha_vencimiento", ""))[:10], "yyyy-MM-dd")
        if qv.isValid():
            self.vencimiento.setDate(qv)
        self.combo_estado.setCurrentText(cot.get("estado", "Pendiente"))
        self.spin_dto_global.setValue(float(cot.get("descuento_pct") or 0))
        self.campo_condiciones.setPlainText(cot.get("condiciones_comerciales", ""))
        self.campo_obs.setPlainText(cot.get("observaciones", ""))
        self.lineas = []
        for it in cot.get("detalle", []):
            prod = self.inv.obtener(it["producto_id"]) or {
                "id": it["producto_id"],
                "codigo_barras": it.get("codigo_barras", ""),
                "nombre": it["descripcion"],
                "unidad": it.get("unidad", "Unidad"),
                "precio_venta": it["precio_unitario"],
                "impuesto_tarifa": it.get("impuesto_tarifa", 0),
                "costo": it.get("costo_unitario", 0),
            }
            self.lineas.append(self.svc.calcular_linea(
                prod, it["cantidad"], it["descuento_pct"],
                precio_unitario=it["precio_unitario"]))
        self._recalcular()

    def _agregar_por_codigo(self) -> None:
        if self.buscador.esta_abierto():
            self.buscador.ocultar()
        cod = self.entrada_prod.text().strip()
        if not cod:
            return
        prod = self.inv.buscar_por_codigo(cod)
        if not prod:
            self._buscar_dialogo(cod)
            return
        self._agregar_producto(prod)
        self.entrada_prod.clear()

    def _buscar_dialogo(self, texto: str = "") -> None:
        dlg = DialogoBuscarProducto(self.inv, texto, parent=self)
        if dlg.exec() == QDialog.Accepted and dlg.producto:
            self._agregar_producto(dlg.producto)
            self.entrada_prod.clear()

    def _agregar_producto(self, prod: dict) -> None:
        for i, l in enumerate(self.lineas):
            if l["producto_id"] == prod["id"]:
                self.lineas[i] = self.svc.calcular_linea(
                    prod, l["cantidad"] + 1, l["descuento_pct"],
                    precio_unitario=l["precio_unitario"])
                self._recalcular()
                return
        self.lineas.append(self.svc.calcular_linea(prod, 1, 0.0))
        self._recalcular()

    def _editar_linea(self, fila: int, _col: int) -> None:
        if fila < 0 or fila >= len(self.lineas):
            return
        l = self.lineas[fila]
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Editar linea - {l['descripcion']}")
        dlg.setStyleSheet(E.HOJA)
        form = QFormLayout(dlg)
        sp_cant = QDoubleSpinBox()
        sp_cant.setRange(0.01, 999999)
        sp_cant.setDecimals(2)
        sp_cant.setValue(float(l["cantidad"]))
        sp_precio = QDoubleSpinBox()
        sp_precio.setRange(0, 9_999_999_999)
        sp_precio.setDecimals(2)
        sp_precio.setValue(float(l["precio_unitario"]))
        sp_dto = QDoubleSpinBox()
        sp_dto.setRange(0, CONFIG.flotante("descuento_maximo", 100.0))
        sp_dto.setDecimals(2)
        sp_dto.setSuffix(" %")
        sp_dto.setValue(float(l["descuento_pct"]))
        form.addRow("Cantidad:", sp_cant)
        form.addRow("Precio unitario:", sp_precio)
        form.addRow("Descuento (%):", sp_dto)
        pie = QHBoxLayout()
        ok = boton("Aplicar", "exito")
        ok.clicked.connect(dlg.accept)
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        pie.addWidget(can)
        pie.addWidget(ok)
        form.addRow(pie)
        if dlg.exec() == QDialog.Accepted:
            prod = self.inv.obtener(l["producto_id"]) or {
                "id": l["producto_id"],
                "codigo_barras": l["codigo_barras"],
                "nombre": l["descripcion"],
                "unidad": l["unidad"],
                "impuesto_tarifa": l["impuesto_tarifa"],
                "costo": l["costo_unitario"],
            }
            self.lineas[fila] = self.svc.calcular_linea(
                prod, sp_cant.value(), sp_dto.value(), precio_unitario=sp_precio.value())
            self._recalcular()

    def _quitar_linea(self) -> None:
        fila = self.tabla.currentRow()
        if 0 <= fila < len(self.lineas):
            self.lineas.pop(fila)
            self._recalcular()

    def _recalcular(self) -> None:
        self.tabla.cargar(
            [[l["codigo_barras"], l["descripcion"], l["cantidad"],
              l["precio_unitario"], l["descuento_pct"], l["impuesto_tarifa"],
              l["subtotal"], l["impuesto_valor"], l["total"]] for l in self.lineas],
            formato={2: "numero", 3: "moneda", 4: "numero", 5: "numero",
                     6: "moneda", 7: "moneda", 8: "moneda"})
        tot = self.svc.totalizar(self.lineas, self.spin_dto_global.value())
        self.lbl_sub.setText(CONFIG.formatear_moneda(tot["subtotal"]))
        self.lbl_dto.setText(CONFIG.formatear_moneda(tot["descuento_valor"]))
        self.lbl_imp.setText(CONFIG.formatear_moneda(tot["impuesto_valor"]))
        self.lbl_tot.setText(CONFIG.formatear_moneda(tot["total"]))

    def _guardar(self) -> None:
        cli_id = self.combo_cliente.currentData()
        cli = next((c for c in self.clientes if c["id"] == cli_id), None)
        if not cli:
            error(self, "Debe seleccionar un cliente.")
            return
        datos = {
            "fecha": self.fecha.date().toString("yyyy-MM-dd"),
            "fecha_vencimiento": self.vencimiento.date().toString("yyyy-MM-dd"),
            "cliente_id": cli["id"],
            "cliente_nombre": cli["nombre"],
            "cliente_doc": cli.get("identificacion", ""),
            "cliente_tel": cli.get("telefono", ""),
            "cliente_dir": cli.get("direccion", ""),
            "cliente_correo": cli.get("correo", ""),
            "descuento_pct": self.spin_dto_global.value(),
            "estado": self.combo_estado.currentText(),
            "condiciones_comerciales": self.campo_condiciones.toPlainText().strip(),
            "observaciones": self.campo_obs.toPlainText().strip(),
        }
        try:
            self.resultado = self.svc.guardar(
                datos, self.lineas, self.usuario,
                self.cotizacion["id"] if self.cotizacion else None)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.accept()


class PanelCotizaciones(QWidget):
    """Gestion de cotizaciones, estados, PDF y conversion a venta."""

    venta_convertida = Signal()

    def __init__(self, servicio: ServicioCotizaciones, inventario, terceros,
                 usuario: str, parent=None):
        super().__init__(parent)
        self.svc = servicio
        self.inv = inventario
        self.terceros = terceros
        self.usuario = usuario
        self._ids: list[int] = []
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por numero, cliente o documento...")
        self.busqueda.textChanged.connect(self.refrescar)
        self.combo_estado = QComboBox()
        self.combo_estado.addItem("Todos")
        for st in ESTADOS_COTIZACION:
            self.combo_estado.addItem(st)
        self.combo_estado.currentIndexChanged.connect(self.refrescar)
        btn_nueva = boton("Nueva cotizacion", "exito")
        btn_nueva.clicked.connect(self.nueva)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(self.combo_estado, 1)
        filtros.addWidget(btn_nueva)
        principal.addLayout(filtros)

        self.tabla = Tabla(["Numero", "Fecha", "Vigencia", "Cliente",
                            "Subtotal", "Descuento", "Impuesto", "Total",
                            "Estado", "Usuario"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_pdf())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        btn_editar = boton("Editar", "secundario")
        btn_editar.clicked.connect(self.editar)
        btn_estado = boton("Cambiar estado", "secundario")
        btn_estado.clicked.connect(self.cambiar_estado)
        btn_pdf = boton("Vista previa / PDF", "secundario")
        btn_pdf.clicked.connect(self.ver_pdf)
        btn_convertir = boton("Convertir en venta", "exito")
        btn_convertir.clicked.connect(self.convertir_a_venta)
        btn_exportar = boton("Exportar listado", "secundario")
        btn_exportar.clicked.connect(self.exportar)
        for b in (btn_editar, btn_estado, btn_pdf, btn_convertir):
            acciones.addWidget(b)
        acciones.addStretch()
        acciones.addWidget(btn_exportar)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        cots = self.svc.listar(
            filtro=self.busqueda.text().strip(),
            estado=self.combo_estado.currentText())
        self._ids = [c["id"] for c in cots]
        self.tabla.cargar(
            [[c["numero"], fecha_legible(c["fecha"]),
              fecha_legible(c["fecha_vencimiento"]), c["cliente_nombre"],
              c["subtotal"], c["descuento_valor"], c["impuesto_valor"],
              c["total"], c["estado"], c["usuario"]] for c in cots],
            formato={4: "moneda", 5: "moneda", 6: "moneda", 7: "moneda"})
        total = sum(float(c["total"]) for c in cots if c["estado"] not in ("Anulada", "Rechazada"))
        self.pie.setText(
            f"{len(cots)} cotizaciones  ·  Valor cotizado vigente: "
            f"{CONFIG.formatear_moneda(total)}")

    def _seleccionada(self) -> dict | None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        return self.svc.obtener(self._ids[fila])

    def nueva(self) -> None:
        dlg = DialogoCotizacion(self.svc, self.inv, self.terceros, self.usuario, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()

    def editar(self) -> None:
        cot = self._seleccionada()
        if not cot:
            aviso(self, "Seleccione una cotizacion.")
            return
        if cot["estado"] in ("Convertida en venta", "Anulada"):
            aviso(self, f"No se puede editar una cotizacion en estado '{cot['estado']}'.")
            return
        dlg = DialogoCotizacion(self.svc, self.inv, self.terceros, self.usuario,
                                cotizacion=cot, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()

    def cambiar_estado(self) -> None:
        cot = self._seleccionada()
        if not cot:
            aviso(self, "Seleccione una cotizacion.")
            return
        opciones = [e for e in ESTADOS_COTIZACION if e != "Convertida en venta"]
        nuevo, ok = QInputDialog.getItem(
            self, "Estado de la cotizacion",
            f"Cotizacion {cot['numero']} ({cot['cliente_nombre']}):",
            opciones, opciones.index(cot["estado"]) if cot["estado"] in opciones else 1, False)
        if not ok:
            return
        try:
            self.svc.cambiar_estado(cot["id"], nuevo, self.usuario)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            return
        self.refrescar()

    def ver_pdf(self) -> None:
        cot = self._seleccionada()
        if not cot:
            aviso(self, "Seleccione una cotizacion.")
            return
        DialogoVistaPrevia(cot, parent=self).exec()

    def convertir_a_venta(self) -> None:
        cot = self._seleccionada()
        if not cot:
            aviso(self, "Seleccione una cotizacion para convertir en venta.")
            return
        if cot["estado"] == "Convertida en venta":
            aviso(self, "Esta cotizacion ya fue convertida en venta.")
            return
        medios = CONFIG.get("medios_pago", ["Efectivo", "Transferencia", "Nequi", "Daviplata", "Tarjeta", "Credito"])
        forma, ok = QInputDialog.getItem(
            self, "Convertir cotizacion a venta",
            f"Cotizacion {cot['numero']} por {CONFIG.formatear_moneda(cot['total'])}\n"
            f"Cliente: {cot['cliente_nombre']}\n\nSeleccione forma de pago:",
            medios, 0, False)
        if not ok:
            return
        if not confirmar(self,
                         f"Se generara la factura de venta vinculada a {cot['numero']} "
                         "y se descontaran las existencias del inventario.\n\nDesea continuar?"):
            return
        try:
            factura = self.svc.convertir_a_venta(cot["id"], self.usuario, forma_pago=forma)
        except (ErrorDatos, ErrorStock) as exc:
            error(self, str(exc))
            return
        self.refrescar()
        self.venta_convertida.emit()
        aviso(self, f"Cotizacion convertida exitosamente.\nFactura generada: {factura['numero']}")

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        cots = self.svc.listar(
            filtro=self.busqueda.text().strip(),
            estado=self.combo_estado.currentText())
        DialogoExportar(
            self, "Listado de cotizaciones",
            ["Numero", "Fecha", "Vigencia", "Cliente", "Subtotal", "Descuento",
             "Impuesto", "Total", "Estado", "Usuario"],
            [[c["numero"], c["fecha"], c["fecha_vencimiento"], c["cliente_nombre"],
              c["subtotal"], c["descuento_valor"], c["impuesto_valor"],
              c["total"], c["estado"], c["usuario"]] for c in cots],
            subtitulo="Cotizaciones registradas").exec()
