# -*- coding: utf-8 -*-
"""Modulo de Facturacion Electronica DIAN - Servicio Gratuito (MOD-011)."""
from __future__ import annotations

import os

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QVBoxLayout, QWidget)

from aplicacion.servicios.servicio_dian import (ESTADOS_DIAN, ServicioDian,
                                                TIPOS_DOCUMENTO_DIAN)
from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import Tabla, aviso, boton, error, titulo_seccion
from interfaz.sistema import abrir_documento
from servicios import ErrorDatos, fecha_legible


class DialogoRegistroDian(QDialog):
    """Registro asistido de documento electronico emitido en el Servicio Gratuito DIAN."""

    def __init__(self, servicio: ServicioDian, fila_venta: dict, usuario: str,
                 parent=None):
        super().__init__(parent)
        self.svc = servicio
        self.fila = fila_venta
        self.usuario = usuario
        self.setWindowTitle(f"Documento electronico DIAN - Venta {fila_venta['venta_numero']}")
        self.setMinimumWidth(620)
        self.setStyleSheet(E.HOJA)
        self._construir()

    def _construir(self) -> None:
        caja = QVBoxLayout(self)
        caja.setContentsMargins(18, 16, 18, 16)
        caja.setSpacing(10)

        verif = self.svc.verificar_datos_cliente(self.fila["venta_id"])
        alerta_cli = ""
        if not verif["completo"]:
            alerta_cli = "\nFaltantes del cliente para DIAN: " + ", ".join(verif["faltantes"])
        info = QLabel(
            f"Venta interna: {self.fila['venta_numero']}  ·  "
            f"Total: {CONFIG.formatear_moneda(self.fila['venta_total'])}\n"
            f"Cliente: {self.fila['cliente_nombre']}  ·  "
            f"Doc: {self.fila['cliente_doc'] or '-'}" + alerta_cli)
        info.setStyleSheet(
            f"background: {'#FFF4E5' if alerta_cli else '#F2F6FA'}; "
            "padding: 10px; border-radius: 6px;")
        info.setWordWrap(True)
        caja.addWidget(info)

        form = QFormLayout()
        self.combo_tipo = QComboBox()
        self.combo_tipo.addItems(list(TIPOS_DOCUMENTO_DIAN))
        if self.fila.get("tipo_documento"):
            self.combo_tipo.setCurrentText(self.fila["tipo_documento"])
        else:
            self.combo_tipo.setCurrentText(
                CONFIG.get("dian_tipo_defecto", "Factura Electronica de Venta"))

        self.campo_prefijo = QLineEdit(
            self.fila.get("prefijo") or CONFIG.get("dian_prefijo", "FE"))
        self.campo_numero = QLineEdit(
            self.fila.get("numero_documento") or str(CONFIG.entero("dian_siguiente", 1)))
        self.fecha_exp = QDateEdit(QDate.currentDate())
        self.fecha_exp.setCalendarPopup(True)
        self.fecha_exp.setDisplayFormat("dd/MM/yyyy")
        if self.fila.get("fecha_expedicion"):
            qd = QDate.fromString(self.fila["fecha_expedicion"][:10], "yyyy-MM-dd")
            if qd.isValid():
                self.fecha_exp.setDate(qd)

        self.campo_cufe = QLineEdit(self.fila.get("cufe") or "")
        self.campo_cufe.setPlaceholderText("CUFE / CUDE entregado por la DIAN")

        self.combo_estado = QComboBox()
        self.combo_estado.addItems(list(ESTADOS_DIAN))
        self.combo_estado.setCurrentText(
            self.fila.get("estado_validacion") or "Emitido")

        self.campo_pdf = QLineEdit(self.fila.get("ruta_pdf") or "")
        btn_pdf = boton("Buscar PDF", "secundario")
        btn_pdf.clicked.connect(lambda: self._elegir_archivo(self.campo_pdf, "PDF (*.pdf)"))
        row_pdf = QHBoxLayout()
        row_pdf.addWidget(self.campo_pdf, 1)
        row_pdf.addWidget(btn_pdf)

        self.campo_xml = QLineEdit(self.fila.get("ruta_xml") or "")
        btn_xml = boton("Buscar XML", "secundario")
        btn_xml.clicked.connect(lambda: self._elegir_archivo(self.campo_xml, "XML (*.xml)"))
        row_xml = QHBoxLayout()
        row_xml.addWidget(self.campo_xml, 1)
        row_xml.addWidget(btn_xml)

        self.campo_obs = QPlainTextEdit(self.fila.get("observaciones") or "")
        self.campo_obs.setMaximumHeight(70)

        form.addRow("Tipo de documento *", self.combo_tipo)
        form.addRow("Prefijo DIAN *", self.campo_prefijo)
        form.addRow("Numero DIAN *", self.campo_numero)
        form.addRow("Fecha de expedicion", self.fecha_exp)
        form.addRow("Estado de validacion *", self.combo_estado)
        form.addRow("CUFE / CUDE oficial", self.campo_cufe)
        form.addRow("Archivo PDF oficial", row_pdf)
        form.addRow("Archivo XML oficial", row_xml)
        form.addRow("Observaciones", self.campo_obs)
        caja.addLayout(form)

        nota = QLabel(
            "Nota legal: El estado 'Validado' exige el CUFE/CUDE o el archivo XML "
            "oficial descargado del Servicio Gratuito DIAN.")
        nota.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        nota.setWordWrap(True)
        caja.addWidget(nota)

        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(self.reject)
        ok = boton("Guardar registro DIAN", "exito")
        ok.clicked.connect(self._guardar)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)

    def _elegir_archivo(self, destino: QLineEdit, filtro: str) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar archivo oficial DIAN",
            os.path.expanduser("~"), filtro)
        if ruta:
            destino.setText(ruta)

    def _guardar(self) -> None:
        datos = {
            "tipo_documento": self.combo_tipo.currentText(),
            "prefijo": self.campo_prefijo.text().strip(),
            "numero_documento": self.campo_numero.text().strip(),
            "fecha_expedicion": self.fecha_exp.date().toString("yyyy-MM-dd"),
            "estado_validacion": self.combo_estado.currentText(),
            "cufe": self.campo_cufe.text().strip(),
            "ruta_pdf": self.campo_pdf.text().strip(),
            "ruta_xml": self.campo_xml.text().strip(),
            "observaciones": self.campo_obs.toPlainText().strip(),
        }
        try:
            self.svc.registrar_documento(self.fila["venta_id"], datos, self.usuario)
        except ErrorDatos as exc:
            error(self, str(exc))
            return
        self.accept()


class PanelDian(QWidget):
    """Gestion asistida de Facturacion Electronica DIAN y conciliacion con ventas POS."""

    def __init__(self, servicio: ServicioDian, usuario: str, parent=None):
        super().__init__(parent)
        self.svc = servicio
        self.usuario = usuario
        self._filas: list[dict] = []
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        guia = QFrame()
        guia.setObjectName("tarjeta")
        l_guia = QVBoxLayout(guia)
        l_guia.setContentsMargins(14, 10, 14, 10)
        l_guia.addWidget(titulo_seccion("Flujo asistido - Servicio Gratuito DIAN"))
        lbl_guia = QLabel(
            "1. Registre la venta en el POS y verifique los datos del cliente.  "
            "2. Emita y transmita el documento en el portal oficial del Servicio Gratuito DIAN.  "
            "3. Registre aqui el numero tributario, CUFE, PDF y XML para conciliar venta y documento.")
        lbl_guia.setWordWrap(True)
        lbl_guia.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        l_guia.addWidget(lbl_guia)
        principal.addWidget(guia)

        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por venta, cliente, numero DIAN o CUFE...")
        self.busqueda.textChanged.connect(self.refrescar)
        self.combo_estado = QComboBox()
        self.combo_estado.addItem("Todos")
        for st in ESTADOS_DIAN:
            self.combo_estado.addItem(st)
        self.combo_estado.currentIndexChanged.connect(self.refrescar)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(self.combo_estado, 1)
        principal.addLayout(filtros)

        self.tabla = Tabla([
            "Venta POS", "Fecha", "Cliente", "Doc. cliente", "Total venta",
            "Tipo doc. DIAN", "Doc. tributario", "Estado DIAN", "CUFE / CUDE",
            "PDF / XML"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.registrar_emision())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        btn_reg = boton("Registrar / Actualizar documento DIAN", "exito")
        btn_reg.clicked.connect(self.registrar_emision)
        btn_verif = boton("Verificar datos cliente", "secundario")
        btn_verif.clicked.connect(self.verificar_cliente)
        btn_pdf = boton("Abrir PDF oficial", "secundario")
        btn_pdf.clicked.connect(self.abrir_pdf_oficial)
        btn_hist = boton("Trazabilidad de eventos", "secundario")
        btn_hist.clicked.connect(self.ver_eventos)
        btn_exp = boton("Exportar conciliacion", "secundario")
        btn_exp.clicked.connect(self.exportar)
        for b in (btn_reg, btn_verif, btn_pdf, btn_hist):
            acciones.addWidget(b)
        acciones.addStretch()
        acciones.addWidget(btn_exp)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        self._filas = self.svc.listar_conciliacion(
            filtro=self.busqueda.text().strip(),
            estado=self.combo_estado.currentText())
        filas_tabla = []
        for r in self._filas:
            doc_num = (f"{r['prefijo']}-{r['numero_documento']}"
                       if r.get("numero_documento") else "-")
            adj = []
            if r.get("ruta_pdf"):
                adj.append("PDF")
            if r.get("ruta_xml"):
                adj.append("XML")
            filas_tabla.append([
                r["venta_numero"], fecha_legible(r["venta_fecha"]),
                r["cliente_nombre"], r["cliente_doc"] or "-",
                r["venta_total"], r["tipo_documento"] or "-",
                doc_num, r["estado_validacion"],
                (r["cufe"][:18] + "...") if len(r["cufe"]) > 18 else (r["cufe"] or "-"),
                " / ".join(adj) if adj else "-",
            ])

        def color_est(val, _fila):
            if val == "Validado":
                return E.VERDE
            if val in ("Rechazado", "Anulado"):
                return E.ROJO
            if val == "Pendiente de emision":
                return E.AMBAR
            return E.AZUL

        self.tabla.cargar(filas_tabla, formato={4: "moneda"}, colorear={7: color_est})
        res = self.svc.resumen()
        self.pie.setText(
            f"{len(self._filas)} ventas  ·  Pendientes de emision: {res['pendientes']}  ·  "
            f"Validados DIAN: {res['validados']}  ·  Rechazados: {res['rechazados']}")

    def _seleccionada(self) -> dict | None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._filas):
            return None
        return self._filas[fila]

    def registrar_emision(self) -> None:
        sel = self._seleccionada()
        if not sel:
            aviso(self, "Seleccione una venta para registrar su documento DIAN.")
            return
        if DialogoRegistroDian(self.svc, sel, self.usuario, parent=self).exec() == QDialog.Accepted:
            self.refrescar()

    def verificar_cliente(self) -> None:
        sel = self._seleccionada()
        if not sel:
            aviso(self, "Seleccione una venta.")
            return
        res = self.svc.verificar_datos_cliente(sel["venta_id"])
        if res["completo"]:
            aviso(self, f"Datos completos para emitir en DIAN.\nCliente: {sel['cliente_nombre']}")
        else:
            aviso(self, "Faltan datos recomendados para facturacion electronica:\n\n- "
                        + "\n- ".join(res["faltantes"]))

    def abrir_pdf_oficial(self) -> None:
        sel = self._seleccionada()
        if not sel or not sel.get("ruta_pdf"):
            aviso(self, "Esta venta no tiene un archivo PDF oficial asociado.")
            return
        if not os.path.exists(sel["ruta_pdf"]):
            error(self, "El archivo PDF asociado ya no se encuentra en la ruta guardada.")
            return
        abrir_documento(sel["ruta_pdf"])

    def ver_eventos(self) -> None:
        sel = self._seleccionada()
        if not sel:
            aviso(self, "Seleccione una venta.")
            return
        doc = self.svc.obtener_por_venta(sel["venta_id"])
        if not doc:
            aviso(self, "Esta venta aun no tiene eventos registrados en DIAN.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Trazabilidad DIAN - {sel['venta_numero']}")
        dlg.resize(720, 400)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        tabla = Tabla(["Fecha", "Estado", "Detalle", "Usuario"])
        tabla.cargar([[fecha_legible(ev["fecha"]), ev["estado"],
                       ev["detalle"], ev["usuario"]] for ev in doc["eventos"]])
        caja.addWidget(tabla, 1)
        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(dlg.accept)
        caja.addWidget(cerrar)
        dlg.exec()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        filas = self.svc.listar_conciliacion(
            filtro=self.busqueda.text().strip(),
            estado=self.combo_estado.currentText())
        DialogoExportar(
            self, "Conciliacion Facturacion Electronica DIAN",
            ["Venta POS", "Fecha", "Cliente", "Identificacion", "Total",
             "Tipo documento", "Numero DIAN", "Estado DIAN", "CUFE"],
            [[r["venta_numero"], r["venta_fecha"], r["cliente_nombre"],
              r["cliente_doc"], r["venta_total"], r["tipo_documento"],
              f"{r['prefijo']}-{r['numero_documento']}" if r.get("numero_documento") else "",
              r["estado_validacion"], r["cufe"]] for r in filas],
            subtitulo="Trazabilidad DIAN Servicio Gratuito").exec()
