# -*- coding: utf-8 -*-
"""Modulo de Caja y Tesoreria (MOD-010)."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QTabWidget, QVBoxLayout, QWidget)

from aplicacion.servicios.servicio_caja import ServicioCaja
from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import (Tabla, TarjetaIndicador, aviso, boton, confirmar, error,
                              titulo_seccion)
from servicios import ErrorDatos, fecha_legible


class PanelCaja(QWidget):
    """Apertura, movimientos (ingresos/egresos/retiros/pagos), arqueo y cierre de caja."""

    cambio_caja = Signal()

    def __init__(self, servicio: ServicioCaja, usuario: str, parent=None):
        super().__init__(parent)
        self.svc = servicio
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        # Barra de estado y acciones de sesion
        barra = QFrame()
        barra.setObjectName("tarjeta")
        caja_b = QHBoxLayout(barra)
        caja_b.setContentsMargins(14, 10, 14, 10)
        self.lbl_estado = QLabel()
        self.lbl_estado.setStyleSheet("font-size: 11pt; font-weight: 700;")
        caja_b.addWidget(self.lbl_estado, 1)
        self.btn_abrir = boton("Abrir caja", "exito")
        self.btn_abrir.clicked.connect(self.abrir_caja)
        self.btn_mov = boton("Registrar movimiento", "secundario")
        self.btn_mov.clicked.connect(self.nuevo_movimiento)
        self.btn_cerrar = boton("Arqueo y cierre de caja", "aviso")
        self.btn_cerrar.clicked.connect(self.cerrar_caja)
        self.btn_exportar = boton("Exportar cierres", "secundario")
        self.btn_exportar.clicked.connect(self.exportar_sesiones)
        for b in (self.btn_abrir, self.btn_mov, self.btn_cerrar, self.btn_exportar):
            caja_b.addWidget(b)
        principal.addWidget(barra)

        # Tarjetas de resumen de la sesion actual
        rejilla = QGridLayout()
        rejilla.setSpacing(10)
        self.card_base = TarjetaIndicador("Base inicial", "$ 0", "", E.AZUL)
        self.card_ing_ef = TarjetaIndicador("Ingresos efectivo", "$ 0", "", E.VERDE)
        self.card_ing_ot = TarjetaIndicador("Otros medios", "$ 0", "Transferencia/Nequi/Tarjeta", E.ACENTO)
        self.card_egr = TarjetaIndicador("Egresos y retiros", "$ 0", "", E.ROJO)
        self.card_esp = TarjetaIndicador("Efectivo esperado", "$ 0", "Base + Ing - Egr - Ret", E.VERDE)
        for i, c in enumerate((self.card_base, self.card_ing_ef, self.card_ing_ot,
                               self.card_egr, self.card_esp)):
            rejilla.addWidget(c, 0, i)
        principal.addLayout(rejilla)

        self.tabs = QTabWidget()

        tab_mov = QWidget()
        l_mov = QVBoxLayout(tab_mov)
        l_mov.setContentsMargins(10, 10, 10, 10)
        self.tabla_mov = Tabla(["Fecha", "Tipo", "Medio de pago", "Concepto",
                                "Valor", "Usuario", "Observacion"])
        l_mov.addWidget(self.tabla_mov, 1)
        l_mov.addWidget(titulo_seccion("Conciliacion por medio de pago (sesion actual)"))
        self.tabla_medios = Tabla(["Medio de pago", "Ingresos", "Egresos", "Neto"])
        self.tabla_medios.setMaximumHeight(190)
        l_mov.addWidget(self.tabla_medios)
        self.tabs.addTab(tab_mov, "Movimientos y conciliacion")

        tab_ses = QWidget()
        l_ses = QVBoxLayout(tab_ses)
        l_ses.setContentsMargins(10, 10, 10, 10)
        self.tabla_sesiones = Tabla([
            "Sesion", "Apertura", "Cierre", "Usuario", "Base inicial",
            "Ing. efectivo", "Ing. otros", "Egr. + Retiros", "Esperado",
            "Contado", "Diferencia", "Estado"])
        l_ses.addWidget(self.tabla_sesiones, 1)
        self.tabs.addTab(tab_ses, "Historial de sesiones y arqueos")

        tab_gastos = QWidget()
        l_gastos = QVBoxLayout(tab_gastos)
        l_gastos.setContentsMargins(10, 10, 10, 10)
        self.tabla_gastos = Tabla(["Fecha", "Concepto", "Categoria", "Medio", "Valor", "Usuario"])
        l_gastos.addWidget(self.tabla_gastos, 1)
        self.tabs.addTab(tab_gastos, "Gastos y egresos")

        principal.addWidget(self.tabs, 1)

    def refrescar(self) -> None:
        res = self.svc.resumen_sesion()
        abierta = res["abierta"]
        self.btn_abrir.setEnabled(not abierta)
        self.btn_mov.setEnabled(abierta)
        self.btn_cerrar.setEnabled(abierta)
        if abierta:
            s = res["sesion"]
            self.lbl_estado.setStyleSheet(f"font-size: 11pt; font-weight: 700; color: {E.VERDE};")
            self.lbl_estado.setText(
                f"CAJA ABIERTA (#{s['id']}) · Apertura: {fecha_legible(s['fecha_apertura'])} "
                f"· Responsable: {s['usuario_apertura']}")
            self.card_base.actualizar(CONFIG.formatear_moneda(res["base_inicial"]))
            self.card_ing_ef.actualizar(CONFIG.formatear_moneda(res["ingresos_efectivo"]))
            self.card_ing_ot.actualizar(CONFIG.formatear_moneda(res["ingresos_otros"]))
            self.card_egr.actualizar(CONFIG.formatear_moneda(
                res["egresos_efectivo"] + res["retiros"]))
            self.card_esp.actualizar(CONFIG.formatear_moneda(res["efectivo_esperado"]))

            movs = self.svc.movimientos_sesion(s["id"])
            self.tabla_mov.cargar(
                [[fecha_legible(m["fecha"]), m["tipo"], m["medio_pago"],
                  m["concepto"], m["valor"], m["usuario"], m["observacion"]]
                 for m in movs],
                formato={4: "moneda"})
            self.tabla_medios.cargar(
                [[p["medio_pago"], p["ingresos"], p["egresos"],
                  float(p["ingresos"] or 0) - float(p["egresos"] or 0)]
                 for p in res["por_medio"]],
                formato={1: "moneda", 2: "moneda", 3: "moneda"})
        else:
            self.lbl_estado.setStyleSheet(f"font-size: 11pt; font-weight: 700; color: {E.AMBAR};")
            self.lbl_estado.setText("CAJA CERRADA · Abra una sesion con la base inicial para operar.")
            for c in (self.card_base, self.card_ing_ef, self.card_ing_ot,
                      self.card_egr, self.card_esp):
                c.actualizar("$ 0")
            self.tabla_mov.cargar([])
            self.tabla_medios.cargar([])

        sesiones = self.svc.listar_sesiones()
        self.tabla_sesiones.cargar(
            [[f"#{s['id']}", fecha_legible(s["fecha_apertura"]),
              fecha_legible(s["fecha_cierre"]) or "-", s["usuario_apertura"],
              s["base_inicial"], s["ingresos_efectivo"], s["ingresos_otros"],
              float(s["egresos_efectivo"] or 0) + float(s["retiros"] or 0),
              s["efectivo_esperado"], s["efectivo_contado"], s["diferencia"],
              s["estado"]] for s in sesiones],
            formato={4: "moneda", 5: "moneda", 6: "moneda", 7: "moneda",
                     8: "moneda", 9: "moneda", 10: "moneda"})

        gastos = self.svc.listar_gastos()
        self.tabla_gastos.cargar(
            [[fecha_legible(g["fecha"]), g["concepto"], g["categoria"],
              g["forma_pago"], g["valor"], g["usuario"]] for g in gastos],
            formato={4: "moneda"})

    def abrir_caja(self) -> None:
        base, ok = QInputDialog.getDouble(
            self, "Apertura de caja",
            "Base inicial en efectivo:", 0.0, 0.0, 999_999_999.0, 2)
        if not ok:
            return
        try:
            self.svc.abrir_caja(base, self.usuario)
        except ErrorDatos as exc:
            error(self, str(exc))
            return
        self.refrescar()
        self.cambio_caja.emit()

    def nuevo_movimiento(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Registrar movimiento de caja")
        dlg.setMinimumWidth(440)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        form = QFormLayout()
        combo_tipo = QComboBox()
        combo_tipo.addItems(["INGRESO", "EGRESO", "RETIRO", "PAGO"])
        combo_medio = QComboBox()
        medios = [m for m in CONFIG.get("medios_pago", ["Efectivo", "Transferencia", "Nequi", "Daviplata", "Tarjeta", "Otros"])
                  if m not in ("Credito", "Pago mixto")]
        combo_medio.addItems(medios)
        campo_conc = QLineEdit()
        campo_cat = QComboBox()
        campo_cat.setEditable(True)
        campo_cat.addItems(["General", "Servicios publicos", "Transporte", "Insumos",
                            "Nomina", "Base / Consignacion", "Otros"])
        spin_val = QDoubleSpinBox()
        spin_val.setRange(0.01, 9_999_999_999)
        spin_val.setDecimals(2)
        spin_val.setGroupSeparatorShown(True)
        campo_obs = QLineEdit()
        form.addRow("Tipo *", combo_tipo)
        form.addRow("Medio de pago *", combo_medio)
        form.addRow("Concepto *", campo_conc)
        form.addRow("Categoria", campo_cat)
        form.addRow("Valor *", spin_val)
        form.addRow("Observacion", campo_obs)
        caja.addLayout(form)
        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        ok = boton("Registrar", "exito")
        def _reg():
            try:
                self.svc.registrar_movimiento(
                    combo_tipo.currentText(), campo_conc.text().strip(),
                    spin_val.value(), combo_medio.currentText(),
                    self.usuario, campo_cat.currentText().strip(),
                    campo_obs.text().strip())
            except ErrorDatos as exc:
                error(dlg, str(exc))
                return
            dlg.accept()
        ok.clicked.connect(_reg)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()
            self.cambio_caja.emit()

    def cerrar_caja(self) -> None:
        res = self.svc.resumen_sesion()
        if not res["abierta"]:
            return
        esperado = res["efectivo_esperado"]
        contado, ok = QInputDialog.getDouble(
            self, "Arqueo y cierre de caja",
            f"Efectivo esperado en caja: {CONFIG.formatear_moneda(esperado)}\n"
            "Ingrese el efectivo fisico contado:",
            esperado, 0.0, 999_999_999.0, 2)
        if not ok:
            return
        obs, ok_obs = QInputDialog.getText(
            self, "Observaciones de cierre", "Notas del arqueo (opcional):")
        if not ok_obs:
            obs = ""
        try:
            cerrada = self.svc.cerrar_caja(contado, self.usuario, obs)
        except ErrorDatos as exc:
            error(self, str(exc))
            return
        self.refrescar()
        self.cambio_caja.emit()
        aviso(self, f"Caja #{cerrada['id']} cerrada correctamente.\n\n"
                    f"Esperado: {CONFIG.formatear_moneda(cerrada['efectivo_esperado'])}\n"
                    f"Contado: {CONFIG.formatear_moneda(cerrada['efectivo_contado'])}\n"
                    f"Diferencia: {CONFIG.formatear_moneda(cerrada['diferencia'])}")

    def exportar_sesiones(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        sesiones = self.svc.listar_sesiones()
        DialogoExportar(
            self, "Historial de cierres de caja",
            ["Sesion", "Apertura", "Cierre", "Usuario", "Base inicial",
             "Ing. efectivo", "Ing. otros", "Egresos y retiros", "Esperado",
             "Contado", "Diferencia", "Estado"],
            [[f"#{s['id']}", s["fecha_apertura"], s["fecha_cierre"],
              s["usuario_apertura"], s["base_inicial"], s["ingresos_efectivo"],
              s["ingresos_otros"],
              float(s["egresos_efectivo"] or 0) + float(s["retiros"] or 0),
              s["efectivo_esperado"], s["efectivo_contado"], s["diferencia"],
              s["estado"]] for s in sesiones],
            subtitulo="Sesiones y arqueos de caja").exec()
