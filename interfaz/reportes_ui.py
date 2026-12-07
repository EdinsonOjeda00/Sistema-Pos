# -*- coding: utf-8 -*-
"""
Modulo de reportes con exportacion a Excel y PDF.

Genera los catorce reportes del sistema sobre un periodo de fechas y los
exporta a Excel (.xlsx) o a PDF listo para imprimir. Tambien ofrece el
cuadro de exportacion reutilizable que usan los demas modulos.
"""
from __future__ import annotations

import os
from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QRadioButton, QVBoxLayout, QWidget)

from config import CONFIG
from exportacion import exportar_pdf_reporte, exportar_reporte
from interfaz import estilo as E
from interfaz.comunes import Tabla, aviso, boton, error, titulo_seccion
from interfaz.sistema import abrir_documento
from servicios import fecha_legible

# Nombre del reporte -> columnas que muestra y exporta
REPORTES = [
    "Resumen general del periodo",
    "Ventas por dia",
    "Ventas por semana",
    "Ventas por mes",
    "Ventas por forma de pago",
    "Productos mas vendidos",
    "Productos con mayor rentabilidad",
    "Ventas por categoria",
    "Ventas por cliente",
    "Inventario disponible",
    "Productos agotados",
    "Productos con existencias bajas",
    "Compras realizadas",
    "Compras por proveedor",
    "Movimientos de inventario",
    "Cuentas por cobrar",
    "Ganancias estimadas",
]


class DialogoExportar(QDialog):
    """Exporta a Excel o PDF la tabla que le entregue cualquier modulo."""

    def __init__(self, parent, titulo: str, columnas: list, filas: list,
                 subtitulo: str = "", totales: dict = None, nombre_archivo: str = None,
                 proporciones: list = None):
        super().__init__(parent)
        self.titulo = titulo
        self.columnas = columnas
        self.filas = filas
        self.subtitulo = subtitulo or titulo
        self.totales = totales or {}
        self.proporciones = proporciones
        self.nombre_archivo = nombre_archivo or titulo
        self.setWindowTitle("Exportar reporte")
        self.setMinimumWidth(460)
        self.setStyleSheet(E.HOJA)

        caja = QVBoxLayout(self)
        caja.setContentsMargins(20, 18, 20, 18)
        caja.setSpacing(10)

        encabezado = QLabel(titulo)
        encabezado.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {E.AZUL};")
        encabezado.setWordWrap(True)
        caja.addWidget(encabezado)

        detalle = QLabel(f"{len(filas)} filas y {len(columnas)} columnas. "
                         "Los valores se exportan tal como se ven en pantalla.")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9.5pt;")
        detalle.setWordWrap(True)
        caja.addWidget(detalle)

        if self.totales:
            resumen = ", ".join(f"{k}: {v}" for k, v in self.totales.items())
            etiqueta_totales = QLabel(resumen)
            etiqueta_totales.setStyleSheet(
                f"background: {E.GRIS_FONDO}; padding: 8px; border-radius: 6px; "
                f"color: {E.AZUL}; font-weight: 600;")
            etiqueta_totales.setWordWrap(True)
            caja.addWidget(etiqueta_totales)
        caja.addSpacing(4)

        self.radio_excel = QRadioButton("Excel (.xlsx) con encabezado, filtros y totales")
        self.radio_excel.setChecked(True)
        self.radio_pdf = QRadioButton("PDF listo para imprimir")
        caja.addWidget(self.radio_excel)
        caja.addWidget(self.radio_pdf)
        caja.addSpacing(8)

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        exportar = boton("Exportar", "exito")
        exportar.setMinimumHeight(38)
        exportar.clicked.connect(self._exportar)
        pie.addWidget(cancelar)
        pie.addWidget(exportar)
        caja.addLayout(pie)

    def _exportar(self) -> None:
        excel = self.radio_excel.isChecked()
        extension = "xlsx" if excel else "pdf"
        filtro = ("Libro de Excel (*.xlsx)" if excel
                  else "Documento PDF (*.pdf)")
        limpio = "".join(c for c in self.nombre_archivo
                         if c.isalnum() or c in " -_").strip() or "Reporte"
        sugerido = os.path.join(os.path.expanduser("~"), f"{limpio}.{extension}")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", sugerido, filtro)
        if not ruta:
            return

        hoja = {"nombre": self.titulo, "subtitulo": self.subtitulo,
                "columnas": self.columnas, "filas": self.filas,
                "totales": self.totales}
        if self.proporciones:
            hoja["proporciones"] = self.proporciones
        try:
            if excel:
                exportar_reporte(ruta, self.titulo, [hoja])
            else:
                exportar_pdf_reporte(ruta, self.titulo, [hoja])
        except Exception as fallo:  # noqa: BLE001
            error(self, f"No se pudo exportar el reporte:\n{fallo}")
            return
        aviso(self, f"Reporte guardado en:\n{ruta}")
        abrir_documento(ruta)
        self.accept()


class PanelReportes(QWidget):
    """Reportes de ventas, utilidad, inventario, compras y cartera."""

    def __init__(self, ventas, inventario, compras, usuario: str, terceros=None,
                 parent=None):
        super().__init__(parent)
        self.ventas = ventas
        self.inv = inventario
        self.compras = compras
        self.terceros = terceros
        self.usuario = usuario
        self.hojas_actuales: list = []
        self.titulo_actual = "Reporte"
        self._construir()
        self.generar()

    # ------------------------------------------------------------ estructura
    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        filtros = QHBoxLayout()
        filtros.setSpacing(8)
        filtros.addWidget(QLabel("Periodo"))
        self.combo_periodo = QComboBox()
        self.combo_periodo.addItems(["Hoy", "Ultimos 7 dias", "Este mes", "Mes anterior",
                                     "Este ano", "Personalizado"])
        self.combo_periodo.currentIndexChanged.connect(self._cambio_periodo)
        filtros.addWidget(self.combo_periodo)

        self.desde = QDateEdit()
        self.desde.setCalendarPopup(True)
        self.desde.setDisplayFormat("dd/MM/yyyy")
        self.hasta = QDateEdit()
        self.hasta.setCalendarPopup(True)
        self.hasta.setDisplayFormat("dd/MM/yyyy")
        hoy = QDate.currentDate()
        self.desde.setDate(QDate(hoy.year(), hoy.month(), 1))
        self.hasta.setDate(hoy)
        filtros.addWidget(QLabel("Desde"))
        filtros.addWidget(self.desde)
        filtros.addWidget(QLabel("Hasta"))
        filtros.addWidget(self.hasta)

        self.combo_reporte = QComboBox()
        self.combo_reporte.addItems(REPORTES)
        self.combo_reporte.currentIndexChanged.connect(self.generar)
        filtros.addWidget(self.combo_reporte, 2)

        generar = boton("Generar reporte")
        generar.clicked.connect(self.generar)
        excel = boton("Exportar Excel", "secundario")
        excel.clicked.connect(lambda: self._exportar(True))
        pdf = boton("Exportar PDF", "secundario")
        pdf.clicked.connect(lambda: self._exportar(False))
        filtros.addWidget(generar)
        filtros.addWidget(excel)
        filtros.addWidget(pdf)
        principal.addLayout(filtros)

        self.resumen = QLabel()
        self.resumen.setStyleSheet(
            f"background: white; border: 1px solid {E.GRIS_BORDE}; border-radius: 8px; "
            f"padding: 10px; color: {E.AZUL}; font-size: 10.5pt; font-weight: 600;")
        self.resumen.setWordWrap(True)
        principal.addWidget(self.resumen)

        self.tabla = Tabla(["Sin datos"])
        principal.addWidget(self.tabla, 1)

        self.hojas = QLabel()
        self.hojas.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.hojas)

        self._cambio_periodo()

    def _cambio_periodo(self) -> None:
        hoy = date.today()
        opcion = self.combo_periodo.currentText()
        if opcion == "Hoy":
            desde = hasta = hoy
        elif opcion == "Ultimos 7 dias":
            desde, hasta = hoy - timedelta(days=6), hoy
        elif opcion == "Este mes":
            desde, hasta = hoy.replace(day=1), hoy
        elif opcion == "Mes anterior":
            primero = hoy.replace(day=1)
            ultimo = primero - timedelta(days=1)
            desde, hasta = ultimo.replace(day=1), ultimo
        elif opcion == "Este ano":
            desde, hasta = hoy.replace(month=1, day=1), hoy
        else:
            return
        self.desde.setDate(QDate(desde.year, desde.month, desde.day))
        self.hasta.setDate(QDate(hasta.year, hasta.month, hasta.day))

    def _rango(self) -> tuple:
        return (self.desde.date().toString("yyyy-MM-dd"),
                self.hasta.date().toString("yyyy-MM-dd"))

    # -------------------------------------------------------------- reportes
    def generar(self) -> None:
        desde, hasta = self._rango()
        reporte = self.combo_reporte.currentText()
        self.titulo_actual = reporte
        self.hojas_actuales = []
        resumen = ""

        if reporte == "Resumen general del periodo":
            resumen, self.hojas_actuales = self._resumen_general(desde, hasta)
        elif reporte == "Ventas por dia":
            resumen, self.hojas_actuales = self._ventas_por_dia(desde, hasta)
        elif reporte == "Ventas por semana":
            resumen, self.hojas_actuales = self._ventas_por_semana(desde, hasta)
        elif reporte == "Ventas por mes":
            resumen, self.hojas_actuales = self._ventas_por_mes(desde, hasta)
        elif reporte == "Ventas por forma de pago":
            resumen, self.hojas_actuales = self._ventas_por_pago(desde, hasta)
        elif reporte == "Productos mas vendidos":
            resumen, self.hojas_actuales = self._mas_vendidos(desde, hasta)
        elif reporte == "Productos con mayor rentabilidad":
            resumen, self.hojas_actuales = self._rentabilidad(desde, hasta)
        elif reporte == "Ventas por categoria":
            resumen, self.hojas_actuales = self._por_categoria(desde, hasta)
        elif reporte == "Ventas por cliente":
            resumen, self.hojas_actuales = self._por_cliente(desde, hasta)
        elif reporte == "Inventario disponible":
            resumen, self.hojas_actuales = self._inventario()
        elif reporte == "Productos agotados":
            resumen, self.hojas_actuales = self._agotados()
        elif reporte == "Productos con existencias bajas":
            resumen, self.hojas_actuales = self._bajas()
        elif reporte == "Compras realizadas":
            resumen, self.hojas_actuales = self._compras(desde, hasta)
        elif reporte == "Compras por proveedor":
            resumen, self.hojas_actuales = self._compras_proveedor(desde, hasta)
        elif reporte == "Movimientos de inventario":
            resumen, self.hojas_actuales = self._movimientos(desde, hasta)
        elif reporte == "Cuentas por cobrar":
            resumen, self.hojas_actuales = self._cuentas_por_cobrar()
        elif reporte == "Ganancias estimadas":
            resumen, self.hojas_actuales = self._ganancias(desde, hasta)

        self.resumen.setText(resumen)
        if not self.hojas_actuales:
            self.hojas_actuales = [{"nombre": reporte, "subtitulo": "Sin datos",
                                    "columnas": ["Sin datos"], "filas": []}]
        nombres = "  ·  ".join(h["nombre"] for h in self.hojas_actuales)
        self.hojas.setText(f"Hojas que se exportan: {nombres}")

    # --------------------------------------------------------- cada reporte
    def _periodo(self, desde: str, hasta: str) -> str:
        return f"Del {fecha_legible(desde)} al {fecha_legible(hasta)}"

    def _resumen_general(self, desde, hasta):
        datos = self.ventas.resumen_periodo(desde, hasta)
        compras = self.compras.resumen_periodo(desde, hasta)
        indicadores = [
            ("Facturas emitidas", datos["facturas"]),
            ("Unidades vendidas", datos["unidades"]),
            ("Venta total", datos["total"]),
            ("Ticket promedio", datos["ticket_promedio"]),
            ("Descuentos otorgados", datos["descuento"]),
            (f"{CONFIG.get('impuesto_nombre', 'IVA')} generado", datos["impuesto"]),
            ("Costo de la mercancia vendida", datos["costo"]),
            ("Utilidad bruta", datos["utilidad"]),
            ("Margen sobre la venta (%)",
             (datos["utilidad"] / datos["total"] * 100.0) if datos["total"] else 0.0),
            ("Compras realizadas", compras["compras"]),
            ("Valor de las compras", compras["total"]),
            ("Productos en catalogo", self.inv.total_productos()),
            ("Unidades en bodega", self.inv.total_unidades()),
            ("Valor del inventario al costo", self.inv.valor_inventario("costo")),
            ("Valor del inventario a la venta", self.inv.valor_inventario("venta")),
            ("Productos agotados", len(self.inv.agotados())),
            ("Productos con existencias bajas", len(self.inv.stock_bajo())),
        ]
        self.tabla.setHorizontalHeaderLabels(["Indicador", "Valor"])
        self.tabla.cargar([[nombre, valor] for nombre, valor in indicadores],
                          formato={1: "numero"})
        resumen = (f"{self._periodo(desde, hasta)}: {datos['facturas']} facturas por "
                   f"{CONFIG.formatear_moneda(datos['total'])}  ·  "
                   f"Utilidad bruta {CONFIG.formatear_moneda(datos['utilidad'])}  ·  "
                   f"Compras {CONFIG.formatear_moneda(compras['total'])}")
        return resumen, [{
            "nombre": "Resumen del periodo", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Indicador", "Valor"],
            "filas": [[nombre, valor] for nombre, valor in indicadores],
            "proporciones": [3.0, 1.2],
            "totales": {"Venta total": datos["total"],
                        "Utilidad bruta": datos["utilidad"],
                        "Valor del inventario al costo":
                            self.inv.valor_inventario("costo")}}]

    def _ventas_por_dia(self, desde, hasta):
        filas = self.ventas.ventas_por_dia(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Dia", "Facturas", "Venta total", "Utilidad"])
        self.tabla.cargar([[fecha_legible(f["dia"]), f["facturas"], f["total"],
                            f["utilidad"]] for f in filas],
                          formato={1: "entero", 2: "moneda", 3: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = (f"{len(filas)} dias con ventas  ·  "
                   f"{CONFIG.formatear_moneda(total)}  ·  {self._periodo(desde, hasta)}")
        return resumen, [{
            "nombre": "Ventas por dia", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Dia", "Facturas", "Venta total", "Utilidad"],
            "filas": [[f["dia"], f["facturas"], float(f["total"] or 0),
                       float(f["utilidad"] or 0)] for f in filas],
            "totales": {"Venta total": total}}]

    def _ventas_por_semana(self, desde, hasta):
        filas = self.ventas.ventas_por_semana(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Semana", "Facturas", "Venta total",
                                              "Utilidad"])
        self.tabla.cargar([[f["semana"], f["facturas"], f["total"], f["utilidad"]]
                           for f in filas],
                          formato={1: "entero", 2: "moneda", 3: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = f"{len(filas)} semanas con movimiento  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Ventas por semana", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Semana", "Facturas", "Venta total", "Utilidad"],
            "filas": [[f["semana"], f["facturas"], float(f["total"] or 0),
                       float(f["utilidad"] or 0)] for f in filas],
            "totales": {"Venta total": total}}]

    def _ventas_por_mes(self, desde, hasta):
        filas = self.ventas.ventas_por_mes(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Mes", "Facturas", "Venta total", "Utilidad"])
        self.tabla.cargar([[f["mes"], f["facturas"], f["total"], f["utilidad"]]
                           for f in filas],
                          formato={1: "entero", 2: "moneda", 3: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = f"{len(filas)} meses con movimiento  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Ventas por mes", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Mes", "Facturas", "Venta total", "Utilidad"],
            "filas": [[f["mes"], f["facturas"], float(f["total"] or 0),
                       float(f["utilidad"] or 0)] for f in filas],
            "totales": {"Venta total": total}}]

    def _ventas_por_pago(self, desde, hasta):
        filas = self.ventas.ventas_por_forma_pago(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Forma de pago", "Facturas", "Total"])
        self.tabla.cargar([[f["forma_pago"], f["facturas"], f["total"]] for f in filas],
                          formato={1: "entero", 2: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = f"{len(filas)} formas de pago utilizadas  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Ventas por forma de pago",
            "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Forma de pago", "Facturas", "Total"],
            "filas": [[f["forma_pago"], f["facturas"], float(f["total"] or 0)]
                      for f in filas],
            "totales": {"Total": total}}]

    def _mas_vendidos(self, desde, hasta):
        filas = self.ventas.productos_mas_vendidos(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Codigo", "Producto", "Unidades vendidas",
                                              "Venta total", "Utilidad"])
        self.tabla.cargar([[f["codigo_barras"], f["descripcion"], f["unidades"],
                            f["total"], f["utilidad"]] for f in filas],
                          formato={2: "numero", 3: "moneda", 4: "moneda"})
        unidades = sum(float(f["unidades"] or 0) for f in filas)
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = (f"{len(filas)} productos  ·  {CONFIG.formatear_numero(unidades, 2)} "
                   f"unidades  ·  {CONFIG.formatear_moneda(total)}")
        return resumen, [{
            "nombre": "Productos mas vendidos", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Codigo", "Producto", "Unidades vendidas", "Venta total",
                         "Utilidad"],
            "filas": [[f["codigo_barras"], f["descripcion"], float(f["unidades"] or 0),
                       float(f["total"] or 0), float(f["utilidad"] or 0)]
                      for f in filas],
            "proporciones": [1.1, 3.0, 1.0, 1.2, 1.2],
            "totales": {"Venta total": total}}]

    def _rentabilidad(self, desde, hasta):
        filas = self.ventas.productos_rentables(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Codigo", "Producto", "Unidades", "Venta",
                                              "Costo", "Utilidad", "Margen %"])
        self.tabla.cargar([[f["codigo_barras"], f["descripcion"], f["unidades"], f["venta"],
                            f["costo"], f["utilidad"], f["margen"]] for f in filas],
                          formato={2: "numero", 3: "moneda", 4: "moneda", 5: "moneda",
                                   6: "numero"})
        utilidad = sum(float(f["utilidad"] or 0) for f in filas)
        resumen = (f"Ordenado por utilidad  ·  {len(filas)} productos  ·  "
                   f"Utilidad {CONFIG.formatear_moneda(utilidad)}")
        return resumen, [{
            "nombre": "Rentabilidad por producto",
            "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Codigo", "Producto", "Unidades", "Venta", "Costo", "Utilidad",
                         "Margen %"],
            "filas": [[f["codigo_barras"], f["descripcion"], float(f["unidades"] or 0),
                       float(f["venta"] or 0), float(f["costo"] or 0),
                       float(f["utilidad"] or 0), float(f["margen"] or 0)]
                      for f in filas],
            "proporciones": [1.1, 2.6, 0.9, 1.1, 1.1, 1.1, 0.9],
            "totales": {"Utilidad total": utilidad}}]

    def _por_categoria(self, desde, hasta):
        filas = self.ventas.ventas_por_categoria(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Categoria", "Unidades", "Venta total",
                                              "Utilidad"])
        self.tabla.cargar([[f["categoria"], f["unidades"], f["total"], f["utilidad"]]
                           for f in filas],
                          formato={1: "numero", 2: "moneda", 3: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = f"{len(filas)} categorias con movimiento  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Ventas por categoria", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Categoria", "Unidades", "Venta total", "Utilidad"],
            "filas": [[f["categoria"], float(f["unidades"] or 0), float(f["total"] or 0),
                       float(f["utilidad"] or 0)] for f in filas],
            "totales": {"Venta total": total}}]

    def _por_cliente(self, desde, hasta):
        filas = self.ventas.ventas_por_cliente(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Cliente", "Facturas", "Total comprado"])
        self.tabla.cargar([[f["cliente_nombre"], f["facturas"], f["total"]]
                           for f in filas], formato={1: "entero", 2: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = f"{len(filas)} clientes atendidos  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Ventas por cliente", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Cliente", "Facturas", "Total comprado"],
            "filas": [[f["cliente_nombre"], f["facturas"], float(f["total"] or 0)]
                      for f in filas],
            "proporciones": [3.0, 1.0, 1.3],
            "totales": {"Total": total}}]

    def _inventario(self):
        productos = self.inv.listar()
        self.tabla.setHorizontalHeaderLabels(["Codigo", "Producto", "Categoria", "Marca",
                                              "Existencia", "Costo", "Precio",
                                              "Valor al costo"])
        self.tabla.cargar([[p["codigo_barras"], p["nombre"], p["categoria"], p["marca"],
                            p["stock"], p["costo"], p["precio_venta"],
                            float(p["stock"]) * float(p["costo"])] for p in productos],
                          formato={4: "numero", 5: "moneda", 6: "moneda", 7: "moneda"})
        costo = self.inv.valor_inventario("costo")
        venta = self.inv.valor_inventario("venta")
        resumen = (f"{len(productos)} productos  ·  Valor al costo "
                   f"{CONFIG.formatear_moneda(costo)}  ·  A la venta "
                   f"{CONFIG.formatear_moneda(venta)}")
        return resumen, [{
            "nombre": "Inventario disponible", "subtitulo": "Existencias actuales",
            "columnas": ["Codigo", "Producto", "Categoria", "Marca", "Existencia",
                         "Costo", "Precio", "Valor al costo"],
            "filas": [[p["codigo_barras"], p["nombre"], p["categoria"], p["marca"],
                       float(p["stock"]), float(p["costo"]), float(p["precio_venta"]),
                       float(p["stock"]) * float(p["costo"])] for p in productos],
            "proporciones": [1.1, 2.8, 1.2, 1.0, 0.9, 1.0, 1.0, 1.2],
            "totales": {"Valor del inventario al costo": costo,
                        "Valor del inventario a la venta": venta}}]

    def _agotados(self):
        productos = self.inv.agotados()
        self.tabla.setHorizontalHeaderLabels(["Codigo", "Producto", "Categoria", "Marca",
                                              "Minimo", "Costo", "Precio"])
        self.tabla.cargar([[p["codigo_barras"], p["nombre"], p["categoria"], p["marca"],
                            p["stock_minimo"], p["costo"], p["precio_venta"]]
                           for p in productos],
                          formato={4: "numero", 5: "moneda", 6: "moneda"})
        resumen = f"{len(productos)} productos sin existencias"
        return resumen, [{
            "nombre": "Productos agotados", "subtitulo": "Sin existencias",
            "columnas": ["Codigo", "Producto", "Categoria", "Marca", "Minimo", "Costo",
                         "Precio"],
            "filas": [[p["codigo_barras"], p["nombre"], p["categoria"], p["marca"],
                       float(p["stock_minimo"]), float(p["costo"]),
                       float(p["precio_venta"])] for p in productos]}]

    def _bajas(self):
        productos = self.inv.stock_bajo()
        self.tabla.setHorizontalHeaderLabels(["Codigo", "Producto", "Categoria",
                                              "Existencia", "Minimo", "Sugerido pedir"])
        self.tabla.cargar([[p["codigo_barras"], p["nombre"], p["categoria"], p["stock"],
                            p["stock_minimo"],
                            max(float(p["stock_minimo"]) * 2 - float(p["stock"]), 0)]
                           for p in productos],
                          formato={3: "numero", 4: "numero", 5: "numero"})
        resumen = f"{len(productos)} productos por debajo del minimo"
        return resumen, [{
            "nombre": "Existencias bajas", "subtitulo": "Productos por reponer",
            "columnas": ["Codigo", "Producto", "Categoria", "Existencia", "Minimo",
                         "Sugerido pedir"],
            "filas": [[p["codigo_barras"], p["nombre"], p["categoria"], float(p["stock"]),
                       float(p["stock_minimo"]),
                       max(float(p["stock_minimo"]) * 2 - float(p["stock"]), 0)]
                      for p in productos]}]

    def _compras(self, desde, hasta):
        filas = self.compras.listar(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Numero", "Fecha", "Proveedor",
                                              "Factura proveedor", "Subtotal", "Total",
                                              "Forma de pago"])
        self.tabla.cargar([[c["numero"], fecha_legible(c["fecha"]),
                            c["proveedor_nombre"], c["factura_proveedor"], c["subtotal"],
                            c["total"], c["forma_pago"]] for c in filas],
                          formato={4: "moneda", 5: "moneda"})
        total = sum(float(c["total"]) for c in filas)
        resumen = f"{len(filas)} compras  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Compras realizadas", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Numero", "Fecha", "Proveedor", "Factura proveedor", "Subtotal",
                         "Total", "Forma de pago"],
            "filas": [[c["numero"], c["fecha"], c["proveedor_nombre"],
                       c["factura_proveedor"], float(c["subtotal"]), float(c["total"]),
                       c["forma_pago"]] for c in filas],
            "proporciones": [1.0, 1.1, 2.6, 1.2, 1.1, 1.1, 1.2],
            "totales": {"Total comprado": total}}]

    def _compras_proveedor(self, desde, hasta):
        filas = self.compras.por_proveedor(desde, hasta)
        self.tabla.setHorizontalHeaderLabels(["Proveedor", "Compras", "Total comprado"])
        self.tabla.cargar([[f["proveedor_nombre"], f["compras"], f["total"]]
                           for f in filas], formato={1: "entero", 2: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        resumen = f"{len(filas)} proveedores  ·  {CONFIG.formatear_moneda(total)}"
        return resumen, [{
            "nombre": "Compras por proveedor", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Proveedor", "Compras", "Total comprado"],
            "filas": [[f["proveedor_nombre"], f["compras"], float(f["total"] or 0)]
                      for f in filas],
            "proporciones": [3.0, 1.0, 1.3],
            "totales": {"Total": total}}]

    def _movimientos(self, desde, hasta):
        movimientos = self.inv.movimientos(desde=desde, hasta=hasta, limite=3000)
        self.tabla.setHorizontalHeaderLabels(["Fecha", "Codigo", "Producto", "Tipo",
                                              "Cantidad", "Saldo", "Referencia", "Usuario"])
        self.tabla.cargar([[fecha_legible(m["fecha"]), m["codigo_barras"], m["producto"],
                            m["tipo"], m["cantidad"], m["saldo"], m["referencia"],
                            m["usuario"]] for m in movimientos],
                          formato={4: "numero", 5: "numero"})
        entradas = sum(float(m["cantidad"]) for m in movimientos
                       if float(m["cantidad"]) > 0)
        salidas = sum(-float(m["cantidad"]) for m in movimientos
                      if float(m["cantidad"]) < 0)
        resumen = (f"{len(movimientos)} movimientos  ·  Ingresos "
                   f"{CONFIG.formatear_numero(entradas, 2)}  ·  Retiros "
                   f"{CONFIG.formatear_numero(salidas, 2)}")
        return resumen, [{
            "nombre": "Movimientos de inventario",
            "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Fecha", "Codigo", "Producto", "Tipo", "Cantidad", "Saldo",
                         "Referencia", "Usuario"],
            "filas": [[m["fecha"], m["codigo_barras"], m["producto"], m["tipo"],
                       float(m["cantidad"]), float(m["saldo"]), m["referencia"],
                       m["usuario"]] for m in movimientos],
            "proporciones": [1.3, 1.1, 2.4, 1.0, 0.9, 0.9, 1.6, 1.1]}]

    def _cuentas_por_cobrar(self):
        filas = self.ventas.cuentas_por_cobrar()
        self.tabla.setHorizontalHeaderLabels(["Factura", "Fecha", "Cliente",
                                              "Identificacion", "Telefono", "Total",
                                              "Estado"])
        self.tabla.cargar([[f["numero"], fecha_legible(f["fecha"]), f["cliente_nombre"],
                            f["cliente_doc"], f["cliente_tel"], f["total"], f["estado"]]
                           for f in filas], formato={5: "moneda"})
        total = sum(float(f["total"] or 0) for f in filas)
        por_cliente: dict = {}
        for fila in filas:
            clave = fila["cliente_nombre"]
            por_cliente[clave] = por_cliente.get(clave, 0.0) + float(fila["total"] or 0)
        resumen = (f"{len(filas)} facturas a credito  ·  Saldo pendiente "
                   f"{CONFIG.formatear_moneda(total)}  ·  {len(por_cliente)} clientes")
        hojas = [{
            "nombre": "Cuentas por cobrar", "subtitulo": "Facturas a credito pendientes",
            "columnas": ["Factura", "Fecha", "Cliente", "Identificacion", "Telefono",
                         "Total", "Estado"],
            "filas": [[f["numero"], f["fecha"], f["cliente_nombre"], f["cliente_doc"],
                       f["cliente_tel"], float(f["total"]), f["estado"]] for f in filas],
            "proporciones": [1.1, 1.2, 2.6, 1.3, 1.3, 1.2, 1.0],
            "totales": {"Total por cobrar": total}}]
        if por_cliente:
            hojas.append({
                "nombre": "Saldo por cliente", "subtitulo": "Resumen de cartera",
                "columnas": ["Cliente", "Saldo pendiente"],
                "filas": [[cliente, redondear(saldo)]
                          for cliente, saldo in sorted(por_cliente.items(),
                                                       key=lambda x: -x[1])],
                "proporciones": [3.0, 1.3],
                "totales": {"Total por cobrar": total}})
        return resumen, hojas

    def _ganancias(self, desde, hasta):
        datos = self.ventas.resumen_periodo(desde, hasta)
        categorias = self.ventas.ventas_por_categoria(desde, hasta)
        margen = (datos["utilidad"] / datos["total"] * 100.0) if datos["total"] else 0.0
        filas = [
            ["Venta total", datos["total"], 100.0 if datos["total"] else 0.0],
            [f"{CONFIG.get('impuesto_nombre', 'IVA')} incluido", datos["impuesto"],
             (datos["impuesto"] / datos["total"] * 100.0) if datos["total"] else 0.0],
            ["Descuentos otorgados", datos["descuento"],
             (datos["descuento"] / datos["total"] * 100.0) if datos["total"] else 0.0],
            ["Costo de la mercancia vendida", datos["costo"],
             (datos["costo"] / datos["total"] * 100.0) if datos["total"] else 0.0],
            ["Utilidad bruta", datos["utilidad"], margen],
        ]
        self.tabla.setHorizontalHeaderLabels(["Concepto", "Valor", "% sobre la venta"])
        self.tabla.cargar(filas, formato={1: "moneda", 2: "numero"})
        resumen = (f"{self._periodo(desde, hasta)}: utilidad bruta "
                   f"{CONFIG.formatear_moneda(datos['utilidad'])}  ·  Margen "
                   f"{CONFIG.formatear_numero(margen, 2)} %")
        hojas = [{
            "nombre": "Ganancias estimadas", "subtitulo": self._periodo(desde, hasta),
            "columnas": ["Concepto", "Valor", "% sobre la venta"],
            "filas": filas, "proporciones": [3.0, 1.4, 1.2],
            "totales": {"Utilidad bruta": datos["utilidad"]}}]
        if categorias:
            hojas.append({
                "nombre": "Utilidad por categoria",
                "subtitulo": "Detalle por categoria de producto",
                "columnas": ["Categoria", "Unidades", "Venta", "Costo", "Utilidad",
                             "Margen %"],
                "filas": [[c["categoria"], float(c["unidades"] or 0),
                           float(c["total"] or 0),
                           float(c["total"] or 0) - float(c["utilidad"] or 0),
                           float(c["utilidad"] or 0),
                           (float(c["utilidad"] or 0) / float(c["total"]) * 100.0)
                           if float(c["total"] or 0) else 0.0] for c in categorias],
                "proporciones": [2.4, 1.0, 1.2, 1.2, 1.2, 1.0],
                "totales": {"Venta total": sum(float(c["total"] or 0)
                                               for c in categorias),
                            "Utilidad total": sum(float(c["utilidad"] or 0)
                                                  for c in categorias)}})
        return resumen, hojas

    # -------------------------------------------------------------- exportar
    def _exportar(self, excel: bool) -> None:
        extension = "xlsx" if excel else "pdf"
        filtro = "Libro de Excel (*.xlsx)" if excel else "Documento PDF (*.pdf)"
        limpio = "".join(c for c in self.titulo_actual
                         if c.isalnum() or c in " -_").strip() or "Reporte"
        sugerido = os.path.join(os.path.expanduser("~"), f"{limpio}.{extension}")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", sugerido, filtro)
        if not ruta:
            return
        try:
            if excel:
                exportar_reporte(ruta, self.titulo_actual, self.hojas_actuales)
            else:
                exportar_pdf_reporte(ruta, self.titulo_actual, self.hojas_actuales)
        except Exception as fallo:  # noqa: BLE001
            error(self, f"No se pudo exportar el reporte:\n{fallo}")
            return
        aviso(self, f"Reporte exportado en:\n{ruta}\n\n"
                    f"Hojas incluidas: {len(self.hojas_actuales)}")
        abrir_documento(ruta)


def redondear(valor: float, decimales: int = 2) -> float:
    return round(float(valor or 0) + 1e-9, decimales)
