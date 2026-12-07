# -*- coding: utf-8 -*-
"""
Buscador inteligente de productos: un desplegable que se abre debajo de un
campo de texto y filtra el catalogo en vivo.

Dos formas de encontrar un producto:
  * Escribiendo el codigo de barras, el codigo interno o la referencia.
  * Escribiendo parte del nombre (dos o tres letras ya bastan).

El comportamiento:
  * Codigo exacto           -> aparece siempre de primero.
  * Nombre que empieza con  -> va antes que el resto.
  * Texto contenido         -> se listan todos los que lo contienen.
  * Productos agotados      -> se muestran en gris y no se pueden agregar.

Teclado:
  * Escribir  -> aparece la lista
  * Flechas arriba/abajo   -> moverse
  * Enter     -> elegir el resaltado
  * Escape    -> cerrar la lista
  * Tab       -> cerrar y pasar al siguiente control
"""
from __future__ import annotations

import unicodedata

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QVBoxLayout)

from config import CONFIG
from interfaz import estilo as E

MARGEN_INFERIOR = 8


def sin_tildes(texto: str) -> str:
    """Quita tildes y pasa a minusculas, para comparar de forma tolerante."""
    if not texto:
        return ""
    normal = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in normal if not unicodedata.combining(c)).lower().strip()


def puntaje(producto: dict, consulta: str) -> int:
    """
    Devuelve la prioridad de coincidencia. Menor valor = aparece primero.
    -1 significa que el producto no coincide y se descarta.
    """
    consulta = sin_tildes(consulta)
    if not consulta:
        return 99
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
    # Todas las palabras escritas deben aparecer en alguna parte del producto
    partes = consulta.split()
    campos = f"{nombre} {marca} {categoria} {referencia} {codigo}"
    if all(parte in campos for parte in partes):
        if all(parte in nombre for parte in partes):
            return 4
        return 5
    return -1


class BuscadorProductos(QFrame):
    """
    Desplegable de resultados. Se abre debajo del campo que lo invoca.

    Uso:
        buscador = BuscadorProductos(ventana, inventario)
        buscador.elegido.connect(mi_funcion)      # recibe el dict del producto
        buscador.instalar_en(self.entrada)        # campo de texto
        buscador.buscar("capacitor")              # abrir a mano, opcional
    """

    elegido = Signal(dict)
    visibilidad_cambiada = Signal(bool)

    def __init__(self, padre, inventario, limite: int = 9, minimo: int = 2):
        super().__init__(padre, Qt.Popup)
        self.inv = inventario
        self.limite = limite
        self.minimo = minimo
        self.campo = None
        self.productos: list = []
        self.al_confirmar = None
        self.setObjectName("buscadorProductos")
        self.setStyleSheet(
            f"QFrame#buscadorProductos {{ background: white; border: 1px solid {E.ACENTO}; "
            "border-radius: 6px; }}")
        self._construir()

    def _construir(self) -> None:
        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(0)

        self.lista = QListWidget()
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setStyleSheet(
            "QListWidget { border: none; background: white; }"
            "QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #EEF2F7; }"
            f"QListWidget::item:selected {{ background: {E.ACENTO}; color: white; }}")
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.itemActivated.connect(self._activar_item)
        self.lista.itemClicked.connect(self._activar_item)
        caja.addWidget(self.lista)

        self.pie = QLabel("")
        self.pie.setStyleSheet(
            f"color: {E.TEXTO_SUAVE}; font-size: 8.5pt; padding: 4px 8px; "
            f"background: {E.GRIS_FONDO};")
        caja.addWidget(self.pie)

    # -------------------------------------------------------------- montaje
    def instalar_en(self, campo: QLineEdit, minimo: int = None,
                    al_confirmar=None) -> None:
        """
        Engancha el buscador a un campo de texto.
        `al_confirmar(texto)` se llama cuando el usuario pulsa Enter sin elegir
        nada de la lista (util para procesar un codigo escaneado).
        """
        self.campo = campo
        if minimo is not None:
            self.minimo = minimo
        self.al_confirmar = al_confirmar
        campo.installEventFilter(self)
        campo.textEdited.connect(self._texto_cambiado)

    def eventFilter(self, objeto, evento):  # noqa: N802
        if objeto is self.campo:
            if evento.type() == QEvent.KeyPress:
                tecla = evento.key()
                if self.isVisible():
                    if tecla in (Qt.Key_Down, Qt.Key_Up):
                        self._mover(1 if tecla == Qt.Key_Down else -1)
                        return True
                    if tecla in (Qt.Key_Return, Qt.Key_Enter):
                        # Con la lista desplegada, Enter elige el producto resaltado
                        self._elegir_resaltado()
                        return True
                    if tecla == Qt.Key_Escape:
                        self.ocultar()
                        return True
                else:
                    if tecla == Qt.Key_Down:
                        self.buscar(self.campo.text())
                        return True
            elif evento.type() in (QEvent.FocusOut, QEvent.Hide):
                QTimer.singleShot(120, self.ocultar)
        return super().eventFilter(objeto, evento)

    # ------------------------------------------------------------- busqueda
    def _texto_cambiado(self, texto: str) -> None:
        self.buscar(texto)

    def buscar(self, consulta: str) -> bool:
        """Filtra el catalogo y despliega la lista. True si hay coincidencias."""
        consulta = (consulta or "").strip()
        if len(consulta) < self.minimo:
            self.ocultar()
            return False
        candidatos = self.inv.listar(filtro="", solo_activos=True)
        puntuados = []
        for producto in candidatos:
            valor = puntaje(producto, consulta)
            if valor >= 0:
                puntuados.append((valor, sin_tildes(producto["nombre"]), producto))
        puntuados.sort(key=lambda x: (x[0], x[1]))
        self.productos = [p for _, _, p in puntuados[:self.limite]]
        if not self.productos:
            self.ocultar()
            return False
        self._llenar(consulta)
        self._colocar()
        ya_visible = self.isVisible()
        self.show()
        self.raise_()
        if not ya_visible:
            self.visibilidad_cambiada.emit(True)
        self.activar()
        return True

    def activar(self) -> None:
        """Deja el teclado en el campo de texto y resalta la primera fila."""
        if self.campo is not None and not self.campo.hasFocus():
            self.campo.setFocus()
        if self.lista.count() and self.lista.currentRow() < 0:
            self.lista.setCurrentRow(0)

    def esta_abierto(self) -> bool:
        return self.isVisible()

    def _llenar(self, consulta: str) -> None:
        self.lista.clear()
        for producto in self.productos:
            stock = float(producto.get("stock") or 0)
            agotado = stock <= 0
            texto = (f"{producto['nombre']}\n"
                     f"{producto['codigo_barras']}"
                     + (f"  ·  Ref. {producto['referencia']}"
                        if producto.get("referencia") else "")
                     + f"  ·  Existencia {CONFIG.formatear_numero(stock, 2)}"
                     + f"  ·  {CONFIG.formatear_moneda(producto['precio_venta'])}")
            item = QListWidgetItem(texto)
            item.setData(Qt.UserRole, producto)
            item.setToolTip(
                f"{producto['nombre']}\n"
                f"Marca: {producto.get('marca') or '-'}\n"
                f"Categoria: {producto.get('categoria') or '-'}\n"
                f"Existencia: {CONFIG.formatear_numero(stock, 2)} "
                f"{producto.get('unidad') or ''}")
            if agotado:
                item.setForeground(QColor(E.TEXTO_SUAVE))
                fuente = item.font()
                fuente.setItalic(True)
                item.setFont(fuente)
                item.setText(texto + "   (AGOTADO - no se puede agregar)")
            elif producto["nombre"].lower().startswith(consulta.lower()):
                fuente = item.font()
                fuente.setBold(True)
                item.setFont(fuente)
            self.lista.addItem(item)
        self.lista.setCurrentRow(0)
        agotados = sum(1 for p in self.productos if float(p.get("stock") or 0) <= 0)
        self.pie.setText(
            f"{len(self.productos)} producto(s) encontrado(s)"
            + (f"  ·  {agotados} agotado(s)" if agotados else "")
            + "   ·   Flechas para moverse, Enter para elegir, Escape para cerrar")

    def _colocar(self) -> None:
        """Situa el desplegable justo debajo del campo."""
        if self.campo is None:
            return
        ancho = max(self.campo.width(), 420)
        alto_fila = 46
        alto = min(len(self.productos), self.limite) * alto_fila + 30
        ancho = min(ancho, self.campo.window().width() - 40)
        posicion = self.campo.mapToGlobal(self.campo.rect().bottomLeft())
        abajo = self.campo.window().mapToGlobal(
            self.campo.window().rect().bottomLeft())
        if posicion.y() + alto > abajo.y() - MARGEN_INFERIOR:
            posicion.setY(self.campo.mapToGlobal(self.campo.rect().topLeft()).y()
                          - alto - 2)
        self.setGeometry(posicion.x(), posicion.y(), ancho, alto)

    def ocultar(self) -> None:
        if self.isVisible():
            self.hide()
            self.visibilidad_cambiada.emit(False)

    # --------------------------------------------------------------- teclado
    def _mover(self, salto: int) -> None:
        if not self.lista.count():
            return
        fila = (self.lista.currentRow() + salto) % self.lista.count()
        self.lista.setCurrentRow(fila)

    def _elegir_resaltado(self) -> None:
        item = self.lista.currentItem()
        if item is None:
            return
        self._activar_item(item)

    def _activar_item(self, item: QListWidgetItem) -> None:
        producto = item.data(Qt.UserRole)
        if not producto:
            return
        if float(producto.get("stock") or 0) <= 0:
            self.pie.setText(
                f"'{producto['nombre']}' no tiene existencias. "
                "Registre una entrada de mercancia o elija otro producto.")
            self.pie.setStyleSheet(
                f"color: {E.ROJO}; font-size: 8.5pt; padding: 4px 8px; "
                f"background: {E.GRIS_FONDO};")
            return
        self.hide()
        if self.campo is not None:
            self.campo.clear()
        self.elegido.emit(producto)
