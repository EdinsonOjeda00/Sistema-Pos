# -*- coding: utf-8 -*-
"""Componentes reutilizables: tarjetas de indicadores, tablas y mensajes."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E


class TarjetaIndicador(QFrame):
    """Tarjeta del tablero con titulo, valor y detalle."""

    def __init__(self, titulo: str, valor: str = "0", detalle: str = "",
                 color: str = None, icono: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("tarjeta")
        self.setMinimumHeight(96)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(14, 12, 14, 12)
        caja.setSpacing(2)

        fila = QHBoxLayout()
        self.etiqueta = QLabel(f"{icono}  {titulo}" if icono else titulo)
        self.etiqueta.setObjectName("kpiTitulo")
        fila.addWidget(self.etiqueta)
        fila.addStretch()
        caja.addLayout(fila)

        self.valor = QLabel(valor)
        self.valor.setObjectName("kpiValor")
        if color:
            self.valor.setStyleSheet(f"color: {color};")
        caja.addWidget(self.valor)

        self.detalle = QLabel(detalle)
        self.detalle.setObjectName("kpiDetalle")
        self.detalle.setWordWrap(True)
        caja.addWidget(self.detalle)
        caja.addStretch()

    def actualizar(self, valor: str, detalle: str = "") -> None:
        self.valor.setText(valor)
        if detalle:
            self.detalle.setText(detalle)


class TarjetaEnlace(TarjetaIndicador):
    """Tarjeta de indicador que abre un modulo al hacer clic."""
    clic = Signal()

    def mousePressEvent(self, evento):  # noqa: N802
        self.clic.emit()
        super().mousePressEvent(evento)


def titulo_seccion(texto: str) -> QLabel:
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("seccionTitulo")
    return etiqueta


def boton(texto: str, tipo: str = "primario", atajo: str = "") -> QPushButton:
    b = QPushButton(texto)
    if tipo == "secundario":
        b.setObjectName("secundario")
    elif tipo == "exito":
        b.setObjectName("exito")
    elif tipo == "peligro":
        b.setObjectName("peligro")
    elif tipo == "aviso":
        b.setObjectName("aviso")
    elif tipo == "enlace":
        b.setObjectName("enlace")
    if atajo:
        b.setShortcut(atajo)
        b.setToolTip(f"{texto} ({atajo})")
    b.setCursor(Qt.PointingHandCursor)
    return b


class Tabla(QTableWidget):
    """Tabla con filas alternas, ordenacion y copiado rapido."""

    def __init__(self, columnas: list, parent=None):
        super().__init__(0, len(columnas), parent)
        self.setHorizontalHeaderLabels(columnas)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableWidget.SelectRows)
        self.setSelectionMode(QTableWidget.ExtendedSelection)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSortingEnabled(True)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(30)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def cargar(self, filas: list, formato: dict = None, colorear: dict = None) -> None:
        """
        Carga datos. `formato` = {indice: "moneda"|"numero"|"entero"},
        `colorear` = {indice: funcion(valor, fila) -> color}.
        """
        formato = formato or {}
        colorear = colorear or {}
        self.setSortingEnabled(False)
        self.setRowCount(0)
        for numero, fila in enumerate(filas):
            self.insertRow(numero)
            for columna, valor in enumerate(fila):
                tipo = formato.get(columna)
                item = QTableWidgetItem()
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if tipo == "moneda":
                    item.setText(CONFIG.formatear_moneda(valor))
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    item.setData(Qt.UserRole, float(valor or 0))
                elif tipo == "numero":
                    item.setText(CONFIG.formatear_numero(valor, 2))
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    item.setData(Qt.UserRole, float(valor or 0))
                elif tipo == "entero":
                    item.setText(str(int(valor or 0)))
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    item.setData(Qt.UserRole, int(valor or 0))
                else:
                    item.setText("" if valor is None else str(valor))
                    item.setData(Qt.UserRole, valor)
                    if columna == 0:
                        item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                if columna in colorear:
                    color = colorear[columna](valor, fila)
                    if color:
                        if isinstance(color, tuple):
                            item.setForeground(QBrush(QColor(color[0])))
                            item.setFont(QFont(item.font().family(), item.font().pointSize(),
                                               QFont.Bold if color[1] else QFont.Normal))
                        else:
                            item.setForeground(QBrush(QColor(color)))
                self.setItem(numero, columna, item)
        self.setSortingEnabled(True)
        self.resizeColumnsToContents()
        for columna in range(self.columnCount()):
            if self.columnWidth(columna) < 80:
                self.setColumnWidth(columna, 80)

    def dato(self, fila: int, columna: int):
        item = self.item(fila, columna)
        if item is None:
            return None
        valor = item.data(Qt.UserRole)
        return valor if valor is not None else item.text()

    def dato_actual(self, columna: int):
        fila = self.currentRow()
        if fila < 0:
            return None
        return self.dato(fila, columna)

    def seleccionar_fila(self, indice: int) -> None:
        if 0 <= indice < self.rowCount():
            self.selectRow(indice)
            self.scrollToItem(self.item(indice, 0))


def aviso(padre, texto: str, titulo: str = "Informacion") -> None:
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Information)
    caja.setWindowTitle(titulo)
    caja.setText(texto)
    caja.exec()


def error(padre, texto: str, titulo: str = "No se pudo completar la operacion") -> None:
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Critical)
    caja.setWindowTitle(titulo)
    caja.setText(texto)
    caja.exec()


def confirmar(padre, texto: str, titulo: str = "Confirmar") -> bool:
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Question)
    caja.setWindowTitle(titulo)
    caja.setText(texto)
    caja.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    caja.setDefaultButton(QMessageBox.No)
    caja.button(QMessageBox.Yes).setText("Si")
    caja.button(QMessageBox.No).setText("No")
    return caja.exec() == QMessageBox.Yes


def pregunta_texto(padre, titulo: str, etiqueta: str) -> str:
    from PySide6.QtWidgets import QInputDialog
    texto, aceptado = QInputDialog.getText(padre, titulo, etiqueta)
    return texto if aceptado else ""


def campo(etiqueta: str, widget: QWidget) -> QWidget:
    """Agrupa etiqueta + widget en una columna."""
    contenedor = QWidget()
    caja = QVBoxLayout(contenedor)
    caja.setContentsMargins(0, 0, 0, 0)
    caja.setSpacing(3)
    texto = QLabel(etiqueta)
    texto.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt; font-weight: 600;")
    caja.addWidget(texto)
    caja.addWidget(widget)
    return contenedor


def limpiar_layout(layout) -> None:
    while layout.count():
        elemento = layout.takeAt(0)
        widget = elemento.widget()
        if widget is not None:
            widget.deleteLater()
        elif elemento.layout() is not None:
            limpiar_layout(elemento.layout())
