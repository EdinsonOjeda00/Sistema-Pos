# -*- coding: utf-8 -*-
"""
Buscador inteligente de productos.

En lugar de una ventana flotante (que se cierra al perder el foco), la lista
de coincidencias se muestra DENTRO del panel de trabajo, justo debajo del
campo de escaneo. Asi no se cierra sola mientras el usuario escribe.

Dos formas de encontrar un producto:
  * Escribiendo el codigo de barras, el codigo interno o la referencia.
  * Escribiendo parte del nombre (con dos letras ya empieza a filtrar).

Orden de los resultados:
  0. Codigo, codigo interno o referencia exactos.
  1. Codigo que empieza con lo escrito.
  2. Nombre que empieza con lo escrito.
  3. Referencia que empieza con lo escrito.
  4. Nombres que contienen todas las palabras escritas.
  5. Coincidencias por marca, categoria o referencia.

Teclado:
  * Escribir            -> la lista se llena debajo del campo
  * Flechas arriba/abajo -> moverse por la lista
  * Enter               -> elegir el producto resaltado
  * Escape              -> limpiar la busqueda
  * Doble clic / clic   -> elegir tambien con el raton
"""
from __future__ import annotations

import unicodedata

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QVBoxLayout)

from config import CONFIG
from interfaz import estilo as E

ALTO_FILA = 42


def sin_tildes(texto) -> str:
    """Quita tildes y pasa a minusculas, para comparar de forma tolerante."""
    if not texto:
        return ""
    normal = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in normal if not unicodedata.combining(c)).lower().strip()


def puntaje(producto: dict, consulta: str) -> int:
    """
    Prioridad de coincidencia: menor valor aparece primero.
    -1 significa que el producto no coincide y se descarta.
    """
    consulta = sin_tildes(consulta)
    if not consulta:
        return -1
    codigo = sin_tildes(producto.get("codigo_barras", ""))
    interno = sin_tildes(producto.get("codigo_interno", "") or "")
    referencia = sin_tildes(producto.get("referencia", "") or "")
    nombre = sin_tildes(producto.get("nombre", ""))
    marca = sin_tildes(producto.get("marca", "") or "")
    categoria = sin_tildes(producto.get("categoria", "") or "")

    if consulta in (codigo, interno, referencia) and consulta:
        return 0
    if codigo.startswith(consulta) or interno.startswith(consulta):
        return 1
    if nombre.startswith(consulta):
        return 2
    if referencia.startswith(consulta):
        return 3
    partes = consulta.split()
    campos = f"{nombre} {marca} {categoria} {referencia} {codigo}"
    if all(parte in campos for parte in partes):
        return 4 if all(parte in nombre for parte in partes) else 5
    return -1


class BuscadorProductos(QFrame):
    """
    Lista de coincidencias que vive dentro del panel, debajo del campo.

        buscador = BuscadorProductos(self, self.inv, layout, indice=1)
        buscador.elegido.connect(self._producto_elegido)
        buscador.instalar_en(self.entrada)
    """

    elegido = Signal(dict)

    def __init__(self, padre, inventario, layout=None, indice: int = None,
                 limite: int = 6, minimo: int = 2):
        super().__init__(padre)
        self.inv = inventario
        self.limite = limite
        self.minimo = minimo
        self.campo = None
        self.productos: list = []
        self.setObjectName("buscadorProductos")
        self.setVisible(False)
        self._construir()
        if layout is not None:
            layout.insertWidget(indice if indice is not None else layout.count(),
                                self)
        self.setMaximumHeight(limite * ALTO_FILA + 30)

    # ------------------------------------------------------------- montaje
    def _construir(self) -> None:
        self.setStyleSheet(
            f"QFrame#buscadorProductos {{ background: white; border: 1px solid "
            f"{E.ACENTO}; border-radius: 6px; }}")
        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(0)

        self.lista = QListWidget()
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setStyleSheet(
            "QListWidget { border: none; background: white; }"
            "QListWidget::item { padding: 5px 8px; border-bottom: 1px solid #EEF2F7; }"
            f"QListWidget::item:selected {{ background: {E.ACENTO}; color: white; }}")
        self.lista.itemActivated.connect(self._activar_item)
        self.lista.itemClicked.connect(self._activar_item)
        caja.addWidget(self.lista)

        self.pie = QLabel("")
        self.pie.setStyleSheet(
            f"color: {E.TEXTO_SUAVE}; font-size: 8.5pt; padding: 3px 8px; "
            f"background: {E.GRIS_FONDO};")
        caja.addWidget(self.pie)

    def instalar_en(self, campo: QLineEdit, minimo: int = None) -> None:
        """Engancha el buscador a un campo de texto."""
        self.campo = campo
        if minimo is not None:
            self.minimo = minimo
        campo.textChanged.connect(self._texto_cambiado)
        campo.installEventFilter(self)

    # -------------------------------------------------------------- teclado
    def eventFilter(self, objeto, evento):  # noqa: N802
        if objeto is self.campo and evento.type() == evento.KeyPress:
            tecla = evento.key()
            if self.isVisible():
                if tecla == Qt.Key_Down:
                    self._mover(1)
                    return True
                if tecla == Qt.Key_Up:
                    self._mover(-1)
                    return True
                if tecla in (Qt.Key_Return, Qt.Key_Enter):
                    self._elegir_resaltado()
                    return True
                if tecla == Qt.Key_Escape:
                    self.limpiar()
                    return True
            elif tecla == Qt.Key_Down:
                self.buscar(self.campo.text())
                return True
        return super().eventFilter(objeto, evento)

    def _mover(self, salto: int) -> None:
        if not self.lista.count():
            return
        fila = (self.lista.currentRow() + salto) % self.lista.count()
        self.lista.setCurrentRow(fila)
        self.lista.scrollToItem(self.lista.item(fila))

    def _elegir_resaltado(self) -> None:
        item = self.lista.currentItem()
        if item is not None:
            self._activar_item(item)

    def _activar_item(self, item: QListWidgetItem) -> None:
        producto = item.data(Qt.UserRole)
        if not producto:
            return
        if float(producto.get("stock") or 0) <= 0:
            self.pie.setText(
                f"'{producto['nombre']}' no tiene existencias. Registre una entrada "
                "de mercancia o elija otro producto.")
            self.pie.setStyleSheet(
                f"color: {E.ROJO}; font-size: 8.5pt; padding: 3px 8px; "
                f"background: {E.GRIS_FONDO};")
            return
        self.limpiar()
        if self.campo is not None:
            self.campo.blockSignals(True)
            self.campo.clear()
            self.campo.blockSignals(False)
        self.elegido.emit(producto)

    # ------------------------------------------------------------- busqueda
    def _texto_cambiado(self, texto: str) -> None:
        self.buscar(texto)

    def buscar(self, consulta: str) -> bool:
        """Filtra el catalogo y muestra la lista. True si hay coincidencias."""
        consulta = (consulta or "").strip()
        if len(consulta) < self.minimo:
            self.limpiar()
            return False
        puntuados = []
        for producto in self.inv.listar(solo_activos=True):
            valor = puntaje(producto, consulta)
            if valor >= 0:
                puntuados.append((valor, sin_tildes(producto["nombre"]), producto))
        puntuados.sort(key=lambda x: (x[0], x[1]))
        self.productos = [p for _, _, p in puntuados[:self.limite]]
        if not self.productos:
            self.pie.setText(f"Sin coincidencias para '{consulta}'.")
            self.pie.setStyleSheet(
                f"color: {E.AMBAR}; font-size: 8.5pt; padding: 3px 8px; "
                f"background: {E.GRIS_FONDO};")
            self.lista.clear()
            self.setVisible(True)
            return False
        self._llenar(consulta)
        self.setVisible(True)
        if self.lista.count():
            self.lista.setCurrentRow(min(max(self.lista.currentRow(), 0),
                                        self.lista.count() - 1))
        return True

    def _llenar(self, consulta: str) -> None:
        self.lista.clear()
        for producto in self.productos:
            stock = float(producto.get("stock") or 0)
            agotado = stock <= 0
            texto = (f"{producto['nombre']}   |   "
                     f"{CONFIG.formatear_numero(stock, 2)} "
                     f"{producto.get('unidad') or ''}   |   "
                     f"{CONFIG.formatear_moneda(producto['precio_venta'])}\n"
                     f"{producto['codigo_barras']}"
                     + (f"   ·   Ref. {producto['referencia']}"
                        if producto.get("referencia") else "")
                     + (f"   ·   {producto.get('marca')}" if producto.get("marca") else ""))
            item = QListWidgetItem(texto)
            item.setData(Qt.UserRole, producto)
            item.setToolTip(
                f"{producto['nombre']}\nMarca: {producto.get('marca') or '-'}\n"
                f"Categoria: {producto.get('categoria') or '-'}\n"
                f"Existencia: {CONFIG.formatear_numero(stock, 2)} "
                f"{producto.get('unidad') or ''}\n"
                f"Precio: {CONFIG.formatear_moneda(producto['precio_venta'])}")
            if agotado:
                item.setForeground(QColor(E.TEXTO_SUAVE))
                fuente = item.font()
                fuente.setItalic(True)
                item.setFont(fuente)
                item.setText(texto + "   (AGOTADO)")
            elif sin_tildes(producto["nombre"]).startswith(sin_tildes(consulta)):
                fuente = item.font()
                fuente.setBold(True)
                item.setFont(fuente)
            self.lista.addItem(item)
        agotados = sum(1 for p in self.productos if float(p.get("stock") or 0) <= 0)
        self.pie.setText(
            f"{len(self.productos)} coincidencia(s)"
            + (f"  ·  {agotados} agotado(s)" if agotados else "")
            + "   ·   Flechas para moverse, Enter para elegir, Escape para limpiar")
        self.pie.setStyleSheet(
            f"color: {E.TEXTO_SUAVE}; font-size: 8.5pt; padding: 3px 8px; "
            f"background: {E.GRIS_FONDO};")

    def limpiar(self) -> None:
        """Oculta la lista y vacia su contenido."""
        self.lista.clear()
        self.productos = []
        self.setVisible(False)

    # Compatibilidad con las versiones anteriores
    def ocultar(self) -> None:
        self.limpiar()

    def esta_abierto(self) -> bool:
        return self.isVisible()

    def activar(self) -> None:
        if self.campo is not None and self.lista.count():
            self.lista.setCurrentRow(0)
