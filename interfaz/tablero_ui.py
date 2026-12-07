# -*- coding: utf-8 -*-
"""Panel principal con los indicadores del negocio."""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout,
                               QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import Tabla, TarjetaIndicador, titulo_seccion
from servicios import fecha_legible


class PanelTablero(QWidget):
    """Tablero de control: ventas, inventario, alertas y ultimos movimientos."""

    abrir_modulo = Signal(str)

    def __init__(self, ventas, inventario, compras, terceros, usuario: str, parent=None):
        super().__init__(parent)
        self.ventas = ventas
        self.inv = inventario
        self.compras = compras
        self.terceros = terceros
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        from PySide6.QtWidgets import QScrollArea
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)

        contenedor = QWidget()
        caja = QVBoxLayout(contenedor)
        caja.setContentsMargins(4, 4, 4, 12)
        caja.setSpacing(12)

        saludo = QLabel()
        saludo.setObjectName("subtituloModulo")
        self.saludo = saludo
        caja.addWidget(saludo)

        # Fila de indicadores
        self.tarjetas = {}
        rejilla = QGridLayout()
        rejilla.setSpacing(12)
        definiciones = [
            ("ventas_dia", "Ventas de hoy", "0", "", E.VERDE, "", "facturacion"),
            ("ventas_mes", "Ventas del mes", "0", "", E.AZUL, "", "reportes"),
            ("utilidad_mes", "Utilidad del mes", "0", "", E.VERDE, "", "reportes"),
            ("productos", "Productos registrados", "0", "", E.AZUL, "", "inventario"),
            ("valor_inventario", "Valor del inventario", "0", "", E.ACENTO, "", "inventario"),
            ("alertas", "Existencias bajas", "0", "", E.AMBAR, "", "inventario"),
            ("agotados", "Productos agotados", "0", "", E.ROJO, "", "inventario"),
            ("clientes", "Clientes registrados", "0", "", E.AZUL, "", "clientes"),
        ]
        for indice, (clave, titulo, valor, detalle, color, icono, modulo) in \
                enumerate(definiciones):
            tarjeta = TarjetaIndicador(titulo, valor, detalle, color, icono)
            tarjeta.setCursor(Qt.PointingHandCursor)
            tarjeta.mousePressEvent = (
                lambda evento, m=modulo: self.abrir_modulo.emit(m))
            self.tarjetas[clave] = tarjeta
            rejilla.addWidget(tarjeta, indice // 4, indice % 4)
        caja.addLayout(rejilla)

        dos_columnas = QHBoxLayout()
        dos_columnas.setSpacing(12)

        izquierda = QVBoxLayout()
        izquierda.addWidget(titulo_seccion("Ultimas facturas generadas"))
        self.tabla_facturas = Tabla(["Factura", "Fecha", "Cliente", "Total",
                                     "Forma de pago"])
        izquierda.addWidget(self.tabla_facturas)
        izquierda.addWidget(titulo_seccion("Productos por agotarse"))
        self.tabla_alertas = Tabla(["Codigo", "Producto", "Existencia", "Minimo"])
        izquierda.addWidget(self.tabla_alertas)
        dos_columnas.addLayout(izquierda, 3)

        derecha = QVBoxLayout()
        derecha.addWidget(titulo_seccion("Ventas de los ultimos 7 dias"))
        self.tabla_dias = Tabla(["Dia", "Facturas", "Total"])
        derecha.addWidget(self.tabla_dias)
        derecha.addWidget(titulo_seccion("Ultimos movimientos de inventario"))
        self.tabla_mov = Tabla(["Fecha", "Producto", "Tipo", "Cantidad"])
        derecha.addWidget(self.tabla_mov)
        dos_columnas.addLayout(derecha, 2)

        caja.addLayout(dos_columnas)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(contenedor)
        area.setStyleSheet("border: none;")
        principal.addWidget(area)

    def refrescar(self) -> None:
        hoy = date.today()
        inicio_mes = hoy.replace(day=1)
        dia_hoy = hoy.strftime("%Y-%m-%d")
        mes_desde = inicio_mes.strftime("%Y-%m-%d")

        resumen_dia = self.ventas.resumen_periodo(dia_hoy, dia_hoy)
        resumen_mes = self.ventas.resumen_periodo(mes_desde, dia_hoy)
        compras_mes = self.compras.resumen_periodo(mes_desde, dia_hoy)
        bajas = self.inv.stock_bajo()
        agotados = self.inv.agotados()
        clientes = self.terceros.listar_clientes()

        self.saludo.setText(
            f"Bienvenido, {self.usuario}. Resumen del negocio al "
            f"{fecha_legible(dia_hoy)}. Ventas, inventario y alertas en tiempo real.")

        self.tarjetas["ventas_dia"].actualizar(
            CONFIG.formatear_moneda(resumen_dia["total"]),
            f"{resumen_dia['facturas']} facturas  ·  "
            f"{CONFIG.formatear_numero(resumen_dia['unidades'], 0)} unidades")
        self.tarjetas["ventas_mes"].actualizar(
            CONFIG.formatear_moneda(resumen_mes["total"]),
            f"{resumen_mes['facturas']} facturas desde el "
            f"{inicio_mes.strftime('%d/%m')}")
        self.tarjetas["utilidad_mes"].actualizar(
            CONFIG.formatear_moneda(resumen_mes["utilidad"]),
            f"Compras del mes: {CONFIG.formatear_moneda(compras_mes['total'])}")
        self.tarjetas["productos"].actualizar(
            str(self.inv.total_productos()),
            f"{CONFIG.formatear_numero(self.inv.total_unidades(), 0)} unidades en bodega")
        self.tarjetas["valor_inventario"].actualizar(
            CONFIG.formatear_moneda(self.inv.valor_inventario("costo")),
            f"A la venta: {CONFIG.formatear_moneda(self.inv.valor_inventario('venta'))}")
        self.tarjetas["alertas"].actualizar(
            str(len(bajas)), "Productos por debajo del minimo")
        self.tarjetas["agotados"].actualizar(
            str(len(agotados)), "Productos sin existencias")
        self.tarjetas["clientes"].actualizar(
            str(len(clientes)), "Clientes en la base de datos")

        facturas = self.ventas.listar(limite=12)
        self.tabla_facturas.cargar(
            [[f["numero"], fecha_legible(f["fecha"]), f["cliente_nombre"], f["total"],
              f["forma_pago"]] for f in facturas], formato={3: "moneda"})

        self.tabla_alertas.cargar(
            [[p["codigo_barras"], p["nombre"], p["stock"], p["stock_minimo"]]
             for p in bajas[:12]], formato={2: "numero", 3: "numero"})

        self.tabla_dias.cargar(
            [[fecha_legible(d["dia"]), d["facturas"], d["total"]]
             for d in self.ventas.ventas_por_dia(
                 (hoy - timedelta(days=6)).strftime("%Y-%m-%d"), dia_hoy)],
            formato={1: "entero", 2: "moneda"})

        self.tabla_mov.cargar(
            [[fecha_legible(m["fecha"]), m["producto"], m["tipo"], m["cantidad"]]
             for m in self.inv.movimientos(limite=12)], formato={3: "numero"})
