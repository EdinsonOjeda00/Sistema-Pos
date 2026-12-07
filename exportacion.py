# -*- coding: utf-8 -*-
"""
Exportacion de reportes a Excel (.xlsx) y a PDF.
Usa openpyxl y reportlab, las dos librerias ya incluidas en el sistema.
"""
from __future__ import annotations

import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table as TablaExcel, TableStyleInfo

from config import CONFIG

AZUL = "0F2A44"
CLARO = "E8EEF6"
GRIS = "F7F9FC"
BORDE = Side(style="thin", color="C9D2DE")


def _estilo_cabecera(hoja, fila: int, columnas: int) -> None:
    for columna in range(1, columnas + 1):
        celda = hoja.cell(row=fila, column=columna)
        celda.font = Font(bold=True, color="FFFFFF", size=10)
        celda.fill = PatternFill("solid", fgColor=AZUL)
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        celda.border = Border(bottom=BORDE)


def _ajustar_anchos(hoja, anchos: list) -> None:
    for indice, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(indice)].width = ancho


def exportar_reporte(ruta: str, titulo: str, hojas: list) -> str:
    """
    Crea un libro de Excel con uno o varios reportes.
    `hojas` = [{"nombre": "...", "columnas": [...], "filas": [[...]], "totales": {...}}]
    """
    libro = Workbook()
    libro.remove(libro.active)
    for indice, definicion in enumerate(hojas):
        hoja = libro.create_sheet(title=(definicion["nombre"] or f"Hoja{indice+1}")[:31])
        hoja.sheet_view.showGridLines = False
        fila_actual = 1

        hoja.cell(row=fila_actual, column=1, value=CONFIG.get("empresa_nombre", ""))
        hoja.cell(row=fila_actual, column=1).font = Font(bold=True, size=13, color=AZUL)
        fila_actual += 1
        hoja.cell(row=fila_actual, column=1, value=definicion.get("subtitulo", titulo))
        hoja.cell(row=fila_actual, column=1).font = Font(size=10, color="5A6472")
        fila_actual += 1
        hoja.cell(row=fila_actual, column=1,
                  value="Generado: " + datetime.now().strftime("%d/%m/%Y %H:%M"))
        hoja.cell(row=fila_actual, column=1).font = Font(size=9, italic=True, color="7A8492")
        fila_actual += 2

        columnas = definicion["columnas"]
        for columna, nombre in enumerate(columnas, start=1):
            hoja.cell(row=fila_actual, column=columna, value=nombre)
        _estilo_cabecera(hoja, fila_actual, len(columnas))
        fila_cabecera = fila_actual
        fila_actual += 1

        filas = definicion.get("filas") or []
        for fila in filas:
            for columna, valor in enumerate(fila, start=1):
                celda = hoja.cell(row=fila_actual, column=columna, value=valor)
                celda.border = Border(bottom=BORDE)
                if isinstance(valor, (int, float)):
                    celda.number_format = "#,##0.00"
                    celda.alignment = Alignment(horizontal="right")
            fila_actual += 1

        if filas:
            ancho = definicion.get("anchos") or [max(14, min(38, len(c) + 6))
                                                for c in columnas]
            _ajustar_anchos(hoja, ancho)
            if len(filas) > 1:
                referencia = (f"A{fila_cabecera}:"
                              f"{get_column_letter(len(columnas))}{fila_actual - 1}")
                tabla = TablaExcel(displayName=f"T{indice+1}", ref=referencia)
                tabla.tableStyleInfo = TableStyleInfo(
                    name="TableStyleLight1", showRowStripes=True)
                hoja.add_table(tabla)
            hoja.freeze_panes = hoja.cell(row=fila_cabecera + 1, column=1)
            hoja.auto_filter.ref = (f"A{fila_cabecera}:"
                                    f"{get_column_letter(len(columnas))}{fila_actual - 1}")

        totales = definicion.get("totales") or {}
        if totales:
            fila_actual += 1
            hoja.cell(row=fila_actual, column=1, value="TOTALES").font = Font(bold=True)
            fila_actual += 1
            for etiqueta, valor in totales.items():
                hoja.cell(row=fila_actual, column=1, value=etiqueta).font = Font(bold=True)
                celda = hoja.cell(row=fila_actual, column=2, value=valor)
                celda.font = Font(bold=False)
                if isinstance(valor, (int, float)):
                    celda.number_format = "#,##0.00"
                fila_actual += 1

    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    libro.save(ruta)
    return ruta


# ------------------------------------------------------------------ PDF
def _fuentes_pdf() -> dict:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    rutas = {
        "normal": "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "negrita": "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    }
    try:
        if "REP" not in pdfmetrics.getRegisteredFontNames():
            for clave, ruta in rutas.items():
                pdfmetrics.registerFont(TTFont(f"REP-{clave}", ruta))
        return {"normal": "REP-normal", "negrita": "REP-negrita"}
    except Exception:  # noqa: BLE001
        return {"normal": "Helvetica", "negrita": "Helvetica-Bold"}


def exportar_pdf_reporte(ruta: str, titulo: str, hojas: list,
                         formato: str = "carta") -> str:
    """Reporte en PDF: primera hoja con titulo, tablas con encabezado repetido."""
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, letter, legal
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                    TableStyle)
    from impresion import tamano_pagina

    f = _fuentes_pdf()
    pagina = tamano_pagina(formato if formato else "carta")
    if formato in ("tiquete80", "tiquete58"):
        pagina = A4
    estilo_titulo = ParagraphStyle("t", fontName=f["negrita"], fontSize=16, leading=19,
                                   textColor=colors.HexColor("#0F2A44"))
    estilo_sub = ParagraphStyle("s", fontName=f["normal"], fontSize=10, leading=13,
                                textColor=colors.HexColor("#5A6472"))
    estilo_celda = ParagraphStyle("c", fontName=f["normal"], fontSize=8.4, leading=10.5)
    estilo_celda_der = ParagraphStyle("cd", fontName=f["normal"], fontSize=8.4,
                                      leading=10.5, alignment=2)
    estilo_enc = ParagraphStyle("e", fontName=f["negrita"], fontSize=8.4, leading=10.5,
                                textColor=colors.white)

    documento = SimpleDocTemplate(ruta, pagesize=pagina, title=titulo,
                                  author=CONFIG.get("empresa_nombre", ""),
                                  leftMargin=15 * mm, rightMargin=15 * mm,
                                  topMargin=15 * mm, bottomMargin=15 * mm)
    ancho = documento.width
    elementos = [Paragraph(escape(str(CONFIG.get("empresa_nombre", ""))), estilo_titulo),
                 Paragraph(escape(titulo), estilo_sub),
                 Paragraph("Generado: " + datetime.now().strftime("%d/%m/%Y %H:%M"),
                           estilo_sub),
                 Spacer(1, 8 * mm)]

    for indice, definicion in enumerate(hojas):
        if indice:
            from reportlab.platypus import PageBreak
            elementos.append(PageBreak())
        elementos.append(Paragraph(escape(definicion["nombre"]), estilo_titulo))
        if definicion.get("subtitulo"):
            elementos.append(Paragraph(escape(definicion["subtitulo"]), estilo_sub))
        elementos.append(Spacer(1, 3 * mm))

        columnas = definicion["columnas"]
        filas = [[Paragraph(escape(str(c)), estilo_enc) for c in columnas]]
        for fila in (definicion.get("filas") or []):
            celdas = []
            for valor in fila:
                texto = CONFIG.formatear_numero(valor, 2) if isinstance(valor, float) \
                    else str(valor)
                estilo = estilo_celda_der if isinstance(valor, (int, float)) else estilo_celda
                celdas.append(Paragraph(escape(texto), estilo))
            filas.append(celdas)

        if len(filas) == 1:
            filas.append([Paragraph("Sin datos en el periodo", estilo_celda)]
                         + [""] * (len(columnas) - 1))

        proporciones = definicion.get("proporciones") or [1.0] * len(columnas)
        suma = sum(proporciones) or 1.0
        anchos = [ancho * p / suma for p in proporciones]
        tabla = Table(filas, colWidths=anchos, repeatRows=1)
        estilos_tabla = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2A44")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D2DE")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
        for i in range(1, len(filas)):
            if i % 2 == 0:
                estilos_tabla.append(("BACKGROUND", (0, i), (-1, i),
                                      colors.HexColor("#F7F9FC")))
        tabla.setStyle(TableStyle(estilos_tabla))
        elementos.append(tabla)

        totales = definicion.get("totales") or {}
        if totales:
            elementos.append(Spacer(1, 4 * mm))
            filas_totales = [[Paragraph(escape(str(k)), estilo_enc),
                              Paragraph(escape(CONFIG.formatear_moneda(v)
                                               if isinstance(v, float) else str(v)),
                                        estilo_enc)] for k, v in totales.items()]
            tabla_totales = Table(filas_totales, colWidths=[ancho * 0.4, ancho * 0.25])
            tabla_totales.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E8EEF6")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D2DE")),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ]))
            elementos.append(tabla_totales)
        elementos.append(Spacer(1, 6 * mm))

    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    documento.build(elementos)
    return ruta
