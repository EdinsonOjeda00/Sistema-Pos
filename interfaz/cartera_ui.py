# -*- coding: utf-8 -*-
"""Modulos de Cuentas por Cobrar (MOD-012) y Cuentas por Pagar (MOD-013)."""
from __future__ import annotations

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout,
                               QWidget)

from aplicacion.servicios.servicio_cartera import ServicioCartera
from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import Tabla, aviso, boton, error
from servicios import ErrorDatos, fecha_legible


class PanelCuentasPorCobrar(QWidget):
    """Gestion de cartera de clientes: saldos, vencimientos, abonos y estado de cuenta."""

    cambio = Signal()

    def __init__(self, cartera: ServicioCartera, terceros, usuario: str, parent=None):
        super().__init__(parent)
        self.cartera = cartera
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
        self.busqueda.setPlaceholderText("Buscar por cliente o numero de documento...")
        self.busqueda.textChanged.connect(self.refrescar)
        self.check_pendientes = QCheckBox("Solo saldos pendientes")
        self.check_pendientes.setChecked(True)
        self.check_pendientes.stateChanged.connect(self.refrescar)
        btn_nueva = boton("Registrar cuenta manual", "secundario")
        btn_nueva.clicked.connect(self.nueva_manual)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(self.check_pendientes)
        filtros.addWidget(btn_nueva)
        principal.addLayout(filtros)

        self.tabla = Tabla([
            "Documento", "Cliente", "Emision", "Vencimiento", "Valor original",
            "Saldo pendiente", "Estado", "Observaciones"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_abonos())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        btn_abono = boton("Registrar abono", "exito")
        btn_abono.clicked.connect(self.registrar_abono)
        btn_hist = boton("Historial de pagos", "secundario")
        btn_hist.clicked.connect(self.ver_abonos)
        btn_exportar = boton("Exportar estado de cuenta", "secundario")
        btn_exportar.clicked.connect(self.exportar)
        acciones.addWidget(btn_abono)
        acciones.addWidget(btn_hist)
        acciones.addStretch()
        acciones.addWidget(btn_exportar)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        filas_bd = self.cartera.listar_cxc(
            filtro=self.busqueda.text().strip(),
            solo_pendientes=self.check_pendientes.isChecked())
        self._ids = [r["id"] for r in filas_bd]
        filas = []
        for r in filas_bd:
            estado = "VENCIDA" if r.get("vencida") else r["estado"]
            filas.append([
                r["numero_documento"], r["cliente_nombre"],
                fecha_legible(r["fecha_emision"]),
                fecha_legible(r["fecha_vencimiento"]),
                r["valor_original"], r["saldo_pendiente"],
                estado, r["observaciones"],
            ])

        def color_est(val, _fila):
            if val == "VENCIDA":
                return E.ROJO
            if val == "Pagada":
                return E.VERDE
            return E.AMBAR

        self.tabla.cargar(filas, formato={4: "moneda", 5: "moneda"},
                          colorear={6: color_est})
        res = self.cartera.resumen_cxc()
        self.pie.setText(
            f"{len(filas_bd)} registros  ·  Total por cobrar: "
            f"{CONFIG.formatear_moneda(res['total'])}  ·  "
            f"Cartera vencida: {CONFIG.formatear_moneda(res['vencido'])}")

    def _seleccionada(self) -> dict | None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        todas = self.cartera.listar_cxc(solo_pendientes=False)
        return next((c for c in todas if c["id"] == self._ids[fila]), None)

    def nueva_manual(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Registrar cuenta por cobrar manual")
        dlg.setMinimumWidth(440)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        form = QFormLayout()
        combo_cli = QComboBox()
        for c in self.terceros.listar_clientes():
            combo_cli.addItem(c["nombre"], c["id"])
        doc = QLineEdit()
        doc.setPlaceholderText("Numero de documento / referencia")
        val = QDoubleSpinBox()
        val.setRange(1, 9_999_999_999)
        val.setDecimals(2)
        val.setGroupSeparatorShown(True)
        venc = QDateEdit(QDate.currentDate().addDays(30))
        venc.setCalendarPopup(True)
        venc.setDisplayFormat("dd/MM/yyyy")
        obs = QLineEdit()
        form.addRow("Cliente *", combo_cli)
        form.addRow("Documento *", doc)
        form.addRow("Valor *", val)
        form.addRow("Vencimiento", venc)
        form.addRow("Observaciones", obs)
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        ok = boton("Guardar", "exito")
        def _ok():
            try:
                self.cartera.crear_cxc_manual(
                    combo_cli.currentData(), combo_cli.currentText(),
                    doc.text().strip(), val.value(),
                    venc.date().toString("yyyy-MM-dd"), self.usuario,
                    obs.text().strip())
            except ErrorDatos as exc:
                error(dlg, str(exc))
                return
            dlg.accept()
        ok.clicked.connect(_ok)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()
            self.cambio.emit()

    def registrar_abono(self) -> None:
        cta = self._seleccionada()
        if not cta:
            aviso(self, "Seleccione una cuenta por cobrar.")
            return
        if float(cta["saldo_pendiente"] or 0) <= 0:
            aviso(self, "Esta cuenta ya se encuentra pagada.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Abono a {cta['numero_documento']} - {cta['cliente_nombre']}")
        dlg.setMinimumWidth(420)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        form = QFormLayout()
        sp = QDoubleSpinBox()
        sp.setRange(0.01, float(cta["saldo_pendiente"]))
        sp.setDecimals(2)
        sp.setGroupSeparatorShown(True)
        sp.setValue(float(cta["saldo_pendiente"]))
        medio = QComboBox()
        medios = [m for m in CONFIG.get("medios_pago", ["Efectivo", "Transferencia", "Nequi", "Daviplata", "Tarjeta", "Otros"])
                  if m not in ("Credito", "Pago mixto")]
        medio.addItems(medios)
        obs = QLineEdit()
        form.addRow("Saldo actual:", QLabel(CONFIG.formatear_moneda(cta["saldo_pendiente"])))
        form.addRow("Valor del abono *", sp)
        form.addRow("Medio de pago *", medio)
        form.addRow("Observacion", obs)
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        ok = boton("Registrar abono", "exito")
        def _ok():
            try:
                res = self.cartera.registrar_abono_cxc(
                    cta["id"], sp.value(), medio.currentText(),
                    self.usuario, obs.text().strip())
            except ErrorDatos as exc:
                error(dlg, str(exc))
                return
            aviso(dlg, f"Recibo {res['recibo']} registrado.\n"
                       f"Saldo restante: {CONFIG.formatear_moneda(res['saldo_pendiente'])}")
            dlg.accept()
        ok.clicked.connect(_ok)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()
            self.cambio.emit()

    def ver_abonos(self) -> None:
        cta = self._seleccionada()
        if not cta:
            aviso(self, "Seleccione una cuenta por cobrar.")
            return
        pagos = self.cartera.pagos_cxc(cta["id"])
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Pagos recibidos - {cta['numero_documento']}")
        dlg.resize(700, 400)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        tabla = Tabla(["Recibo", "Fecha", "Medio", "Valor", "Usuario", "Observacion"])
        tabla.cargar(
            [[p["recibo_numero"], fecha_legible(p["fecha"]), p["medio_pago"],
              p["valor"], p["usuario"], p["observacion"]] for p in pagos],
            formato={3: "moneda"})
        caja.addWidget(tabla, 1)
        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(dlg.accept)
        caja.addWidget(cerrar)
        dlg.exec()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        filas = self.cartera.listar_cxc(
            filtro=self.busqueda.text().strip(),
            solo_pendientes=self.check_pendientes.isChecked())
        DialogoExportar(
            self, "Estado de Cuentas por Cobrar",
            ["Documento", "Cliente", "Emision", "Vencimiento", "Valor original",
             "Saldo pendiente", "Estado"],
            [[r["numero_documento"], r["cliente_nombre"], r["fecha_emision"],
              r["fecha_vencimiento"], r["valor_original"], r["saldo_pendiente"],
              "Vencida" if r.get("vencida") else r["estado"]] for r in filas],
            subtitulo="Cartera de clientes",
            totales={"Total saldo pendiente": sum(float(r["saldo_pendiente"]) for r in filas)}).exec()


class PanelCuentasPorPagar(QWidget):
    """Gestion de obligaciones con proveedores: vencimientos, pagos parciales e informes."""

    cambio = Signal()

    def __init__(self, cartera: ServicioCartera, terceros, usuario: str, parent=None):
        super().__init__(parent)
        self.cartera = cartera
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
        self.busqueda.setPlaceholderText("Buscar por proveedor o numero de documento...")
        self.busqueda.textChanged.connect(self.refrescar)
        self.check_pendientes = QCheckBox("Solo saldos pendientes")
        self.check_pendientes.setChecked(True)
        self.check_pendientes.stateChanged.connect(self.refrescar)
        btn_nueva = boton("Registrar obligacion manual", "secundario")
        btn_nueva.clicked.connect(self.nueva_manual)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(self.check_pendientes)
        filtros.addWidget(btn_nueva)
        principal.addLayout(filtros)

        self.tabla = Tabla([
            "Documento", "Proveedor", "Emision", "Vencimiento", "Valor original",
            "Saldo pendiente", "Estado", "Observaciones"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_pagos())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        btn_pago = boton("Registrar pago / abono", "exito")
        btn_pago.clicked.connect(self.registrar_pago)
        btn_hist = boton("Historial de pagos", "secundario")
        btn_hist.clicked.connect(self.ver_pagos)
        btn_exportar = boton("Exportar informe CxP", "secundario")
        btn_exportar.clicked.connect(self.exportar)
        acciones.addWidget(btn_pago)
        acciones.addWidget(btn_hist)
        acciones.addStretch()
        acciones.addWidget(btn_exportar)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        filas_bd = self.cartera.listar_cxp(
            filtro=self.busqueda.text().strip(),
            solo_pendientes=self.check_pendientes.isChecked())
        self._ids = [r["id"] for r in filas_bd]
        filas = []
        for r in filas_bd:
            estado = "VENCIDA" if r.get("vencida") else r["estado"]
            filas.append([
                r["numero_documento"], r["proveedor_nombre"],
                fecha_legible(r["fecha_emision"]),
                fecha_legible(r["fecha_vencimiento"]),
                r["valor_original"], r["saldo_pendiente"],
                estado, r["observaciones"],
            ])

        def color_est(val, _fila):
            if val == "VENCIDA":
                return E.ROJO
            if val == "Pagada":
                return E.VERDE
            return E.AMBAR

        self.tabla.cargar(filas, formato={4: "moneda", 5: "moneda"},
                          colorear={6: color_est})
        res = self.cartera.resumen_cxp()
        self.pie.setText(
            f"{len(filas_bd)} obligaciones  ·  Total por pagar: "
            f"{CONFIG.formatear_moneda(res['total'])}  ·  "
            f"Vencido: {CONFIG.formatear_moneda(res['vencido'])}")

    def _seleccionada(self) -> dict | None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        todas = self.cartera.listar_cxp(solo_pendientes=False)
        return next((c for c in todas if c["id"] == self._ids[fila]), None)

    def nueva_manual(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Registrar obligacion con proveedor")
        dlg.setMinimumWidth(440)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        form = QFormLayout()
        combo_prov = QComboBox()
        for p in self.terceros.listar_proveedores():
            combo_prov.addItem(p["nombre"], p["id"])
        doc = QLineEdit()
        doc.setPlaceholderText("Numero de factura del proveedor")
        val = QDoubleSpinBox()
        val.setRange(1, 9_999_999_999)
        val.setDecimals(2)
        val.setGroupSeparatorShown(True)
        venc = QDateEdit(QDate.currentDate().addDays(30))
        venc.setCalendarPopup(True)
        venc.setDisplayFormat("dd/MM/yyyy")
        obs = QLineEdit()
        form.addRow("Proveedor *", combo_prov)
        form.addRow("Documento *", doc)
        form.addRow("Valor *", val)
        form.addRow("Vencimiento", venc)
        form.addRow("Observaciones", obs)
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        ok = boton("Guardar", "exito")
        def _ok():
            try:
                self.cartera.crear_cxp_manual(
                    combo_prov.currentData(), combo_prov.currentText(),
                    doc.text().strip(), val.value(),
                    venc.date().toString("yyyy-MM-dd"), self.usuario,
                    obs.text().strip())
            except ErrorDatos as exc:
                error(dlg, str(exc))
                return
            dlg.accept()
        ok.clicked.connect(_ok)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()
            self.cambio.emit()

    def registrar_pago(self) -> None:
        cta = self._seleccionada()
        if not cta:
            aviso(self, "Seleccione una obligacion.")
            return
        if float(cta["saldo_pendiente"] or 0) <= 0:
            aviso(self, "Esta obligacion ya esta pagada.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Pago a {cta['proveedor_nombre']} ({cta['numero_documento']})")
        dlg.setMinimumWidth(420)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        form = QFormLayout()
        sp = QDoubleSpinBox()
        sp.setRange(0.01, float(cta["saldo_pendiente"]))
        sp.setDecimals(2)
        sp.setGroupSeparatorShown(True)
        sp.setValue(float(cta["saldo_pendiente"]))
        medio = QComboBox()
        medios = [m for m in CONFIG.get("medios_pago", ["Efectivo", "Transferencia", "Nequi", "Daviplata", "Tarjeta", "Otros"])
                  if m not in ("Credito", "Pago mixto")]
        medio.addItems(medios)
        obs = QLineEdit()
        form.addRow("Saldo pendiente:", QLabel(CONFIG.formatear_moneda(cta["saldo_pendiente"])))
        form.addRow("Valor del pago *", sp)
        form.addRow("Medio de pago *", medio)
        form.addRow("Observacion", obs)
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        ok = boton("Registrar pago", "exito")
        def _ok():
            try:
                res = self.cartera.registrar_pago_cxp(
                    cta["id"], sp.value(), medio.currentText(),
                    self.usuario, obs.text().strip())
            except ErrorDatos as exc:
                error(dlg, str(exc))
                return
            aviso(dlg, f"Comprobante {res['comprobante']} registrado.\n"
                       f"Saldo restante: {CONFIG.formatear_moneda(res['saldo_pendiente'])}")
            dlg.accept()
        ok.clicked.connect(_ok)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()
            self.cambio.emit()

    def ver_pagos(self) -> None:
        cta = self._seleccionada()
        if not cta:
            aviso(self, "Seleccione una obligacion.")
            return
        pagos = self.cartera.pagos_cxp(cta["id"])
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Pagos realizados - {cta['numero_documento']}")
        dlg.resize(700, 400)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        tabla = Tabla(["Comprobante", "Fecha", "Medio", "Valor", "Usuario", "Observacion"])
        tabla.cargar(
            [[p["comprobante_numero"], fecha_legible(p["fecha"]), p["medio_pago"],
              p["valor"], p["usuario"], p["observacion"]] for p in pagos],
            formato={3: "moneda"})
        caja.addWidget(tabla, 1)
        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(dlg.accept)
        caja.addWidget(cerrar)
        dlg.exec()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        filas = self.cartera.listar_cxp(
            filtro=self.busqueda.text().strip(),
            solo_pendientes=self.check_pendientes.isChecked())
        DialogoExportar(
            self, "Informe de Cuentas por Pagar",
            ["Documento", "Proveedor", "Emision", "Vencimiento", "Valor original",
             "Saldo pendiente", "Estado"],
            [[r["numero_documento"], r["proveedor_nombre"], r["fecha_emision"],
              r["fecha_vencimiento"], r["valor_original"], r["saldo_pendiente"],
              "Vencida" if r.get("vencida") else r["estado"]] for r in filas],
            subtitulo="Obligaciones con proveedores",
            totales={"Total por pagar": sum(float(r["saldo_pendiente"]) for r in filas)}).exec()
