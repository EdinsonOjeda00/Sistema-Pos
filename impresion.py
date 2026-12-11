# -*- coding: utf-8 -*-
"""
Generacion del documento de factura en PDF con reportlab (formato vectorial,
listo para cualquier impresora instalada).

Formatos soportados:
    carta       216 x 279 mm
    oficio      216 x 356 mm
    a4          210 x 297 mm
    tiquete80   80 mm de ancho (impresora termica POS)
    tiquete58   58 mm de ancho (impresora termica POS)
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, letter, legal
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

from config import CONFIG
from servicios import fecha_legible

MM = mm
TAMANOS_MM = {
    "carta": (216, 279),
    "oficio": (216, 356),
    "a4": (210, 297),
    "tiquete80": (80, 297),
    "tiquete58": (58, 297),
}
ETIQUETAS_FORMATO = {
    "carta": "Carta (216 x 279 mm)",
    "oficio": "Oficio (216 x 356 mm)",
    "a4": "A4 (210 x 297 mm)",
    "tiquete80": "Tirilla 80 mm (impresora POS)",
    "tiquete58": "Tirilla 58 mm (impresora POS)",
}

_FUENTES = {"normal": "Helvetica", "negrita": "Helvetica-Bold",
            "cursiva": "Helvetica-Oblique", "negrita_cursiva": "Helvetica-BoldOblique"}

RUTAS_FUENTES = {
    "normal": "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "negrita": "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "cursiva": "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
    "negrita_cursiva": "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
}


def registrar_fuentes() -> dict:
    """Registra una fuente TrueType para conservar tildes y enes."""
    global _FUENTES
    try:
        if "SIF" not in pdfmetrics.getRegisteredFontNames():
            for clave, ruta in RUTAS_FUENTES.items():
                if not os.path.exists(ruta):
                    raise FileNotFoundError(ruta)
                pdfmetrics.registerFont(TTFont(f"SIF-{clave}", ruta))
            pdfmetrics.registerFontFamily(
                "SIF-normal", normal="SIF-normal", bold="SIF-negrita",
                italic="SIF-cursiva", boldItalic="SIF-negrita_cursiva")
        _FUENTES = {"normal": "SIF-normal", "negrita": "SIF-negrita",
                    "cursiva": "SIF-cursiva", "negrita_cursiva": "SIF-negrita_cursiva"}
    except Exception:  # noqa: BLE001 - si no hay fuente, se usa Helvetica
        pass
    return _FUENTES


def tamano_pagina(formato: Optional[str] = None):
    """Devuelve el tamano de pagina en puntos segun la configuracion."""
    formato = formato or CONFIG.get("formato_impresion", "carta")
    if formato == "personalizado":
        ancho = CONFIG.flotante("ancho_papel", 216)
        alto = CONFIG.flotante("alto_papel", 279)
        return (ancho * MM, alto * MM)
    if formato == "carta":
        return letter
    if formato == "oficio":
        return legal
    if formato == "a4":
        return A4
    if formato in ("tiquete80", "tiquete58"):
        ancho_mm = 80 if formato == "tiquete80" else 58
        alto_mm = CONFIG.flotante("alto_papel", 297)
        return (ancho_mm * MM, alto_mm * MM)
    return letter


def es_tirilla(formato: Optional[str] = None) -> bool:
    return (formato or CONFIG.get("formato_impresion", "carta")) in ("tiquete80", "tiquete58")


# ------------------------------------------------------------------ estilos
def estilos(escala: float = 1.0, compacto: bool = False) -> dict:
    registrar_fuentes()
    f = _FUENTES
    base = 9.0 if compacto else 9.6
    base *= escala
    titulo = 15.0 * escala if not compacto else 12.0 * escala
    return {
        "empresa": ParagraphStyle("empresa", fontName=f["negrita"], fontSize=titulo,
                                  leading=titulo * 1.15, alignment=TA_LEFT,
                                  textColor=colors.HexColor("#0F2A44")),
        "empresa_centro": ParagraphStyle("empresa_c", fontName=f["negrita"],
                                         fontSize=titulo * 0.78, leading=titulo * 0.9,
                                         alignment=TA_CENTER,
                                         textColor=colors.HexColor("#0F2A44")),
        "dato": ParagraphStyle("dato", fontName=f["normal"], fontSize=base,
                               leading=base * 1.32),
        "dato_der": ParagraphStyle("dato_der", fontName=f["normal"], fontSize=base,
                                   leading=base * 1.32, alignment=TA_RIGHT),
        "etiqueta": ParagraphStyle("etiqueta", fontName=f["negrita"], fontSize=base,
                                   leading=base * 1.32),
        "titulo_doc": ParagraphStyle("titulo_doc", fontName=f["negrita"],
                                     fontSize=13.5 * escala, leading=15 * escala,
                                     alignment=TA_RIGHT,
                                     textColor=colors.HexColor("#0F2A44")),
        "numero_doc": ParagraphStyle("numero_doc", fontName=f["negrita"],
                                     fontSize=11 * escala, leading=13 * escala,
                                     alignment=TA_RIGHT,
                                     textColor=colors.HexColor("#B3261E")),
        "seccion": ParagraphStyle("seccion", fontName=f["negrita"], fontSize=base * 1.03,
                                  leading=base * 1.35, spaceBefore=2, spaceAfter=1,
                                  textColor=colors.HexColor("#0F2A44")),
        "encabezado": ParagraphStyle("encabezado", fontName=f["negrita"], fontSize=base,
                                     leading=base * 1.25, alignment=TA_LEFT,
                                     textColor=colors.white),
        "encabezado_der": ParagraphStyle("encabezado_der", fontName=f["negrita"],
                                         fontSize=base, leading=base * 1.25,
                                         alignment=TA_RIGHT, textColor=colors.white),
        "encabezado_centro": ParagraphStyle("encabezado_centro", fontName=f["negrita"],
                                            fontSize=base, leading=base * 1.25,
                                            alignment=TA_CENTER, textColor=colors.white),
        "celda": ParagraphStyle("celda", fontName=f["normal"], fontSize=base,
                                leading=base * 1.3),
        "celda_der": ParagraphStyle("celda_der", fontName=f["normal"], fontSize=base,
                                    leading=base * 1.3, alignment=TA_RIGHT),
        "celda_centro": ParagraphStyle("celda_centro", fontName=f["normal"], fontSize=base,
                                       leading=base * 1.3, alignment=TA_CENTER),
        "celda_peq": ParagraphStyle("celda_peq", fontName=f["normal"],
                                    fontSize=base * 0.85, leading=base * 1.1,
                                    textColor=colors.HexColor("#5A6472")),
        "celda_peq_der": ParagraphStyle("celda_peq_der", fontName=f["normal"],
                                        fontSize=base * 0.85, leading=base * 1.1,
                                        alignment=TA_RIGHT,
                                        textColor=colors.HexColor("#5A6472")),
        "negrita_der": ParagraphStyle("negrita_der", fontName=f["negrita"], fontSize=base,
                                      leading=base * 1.3, alignment=TA_RIGHT),
        "total_der": ParagraphStyle("total_der", fontName=f["negrita"],
                                    fontSize=base * 1.32, leading=base * 1.45,
                                    alignment=TA_RIGHT,
                                    textColor=colors.HexColor("#0F2A44")),
        "centrado": ParagraphStyle("centrado", fontName=f["normal"], fontSize=base,
                                   leading=base * 1.35, alignment=TA_CENTER),
        "centrado_peq": ParagraphStyle("centrado_peq", fontName=f["normal"],
                                       fontSize=base * 0.82, leading=base * 1.15,
                                       alignment=TA_CENTER,
                                       textColor=colors.HexColor("#5A6472")),
        "centrado_negrita": ParagraphStyle("centrado_negrita", fontName=f["negrita"],
                                           fontSize=base, leading=base * 1.35,
                                           alignment=TA_CENTER),
    }


def _esc(texto) -> str:
    """Escapa el texto para que reportlab no interprete etiquetas."""
    from xml.sax.saxutils import escape
    return escape(str(texto if texto is not None else ""))


# --------------------------------------------------------------- documento
class DocumentoFactura(BaseDocTemplate):
    """Documento con pie de pagina y soporte de formatos personalizados."""

    def __init__(self, ruta: str, formato: Optional[str] = None, escala: float = 1.0,
                 margenes: Optional[tuple] = None, orientacion: str = "vertical",
                 titulo: str = "Factura de venta", **kw):
        formato = formato or CONFIG.get("formato_impresion", "carta")
        pagina = tamano_pagina(formato)
        ancho, alto = pagina
        if orientacion == "horizontal" and not es_tirilla(formato):
            ancho, alto = alto, ancho
        if margenes:
            izq, der, sup, inf = margenes
        else:
            izq = CONFIG.flotante("margen_izq", 10) * MM
            der = CONFIG.flotante("margen_der", 10) * MM
            sup = CONFIG.flotante("margen_sup", 10) * MM
            inf = CONFIG.flotante("margen_inf", 10) * MM
        self.formato = formato
        self.escala = escala / 100.0 if escala > 5 else escala
        self.titulo_documento = titulo
        self.es_cotizacion = "cotiz" in titulo.lower()
        super().__init__(ruta, pagesize=(ancho, alto),
                         leftMargin=izq, rightMargin=der, topMargin=sup,
                         bottomMargin=inf, title=titulo,
                         author=CONFIG.get("empresa_nombre", ""),
                         subject="Factura de venta",
                         creator="Sistema Integral de Facturacion, Ventas e Inventario",
                         **kw)
        marco = Frame(self.leftMargin, self.bottomMargin,
                      self.width, self.height, id="cuerpo",
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([PageTemplate(id="principal", frames=[marco],
                                            onPage=self._pie)])

    def _pie(self, lienzo, doc) -> None:
        escala = self.escala * 100.0
        if abs(escala - 100.0) > 0.01:
            lienzo.saveState()
            lienzo.translate(0, doc.pagesize[1] * (1 - self.escala))
            lienzo.scale(self.escala, self.escala)
        pie = ("Cotizacion comercial sujeta a vigencia y disponibilidad."
               if getattr(self, "es_cotizacion", False)
               else CONFIG.get("mensaje_pie", ""))
        if pie and not es_tirilla(self.formato):
            lienzo.saveState()
            lienzo.setFont(_FUENTES["normal"], 7.5)
            lienzo.setFillColor(colors.HexColor("#7A8492"))
            lienzo.drawCentredString(doc.pagesize[0] / 2, doc.bottomMargin - 5 * MM,
                                     f"{pie}  |  Pagina {doc.page}")
            lienzo.restoreState()
        if abs(escala - 100.0) > 0.01:
            lienzo.restoreState()


# ------------------------------------------------------------------ bloques
def _bloque_encabezado(factura: dict, est: dict, ancho: float, compacto: bool) -> Table:
    empresa = [
        Paragraph(_esc(CONFIG.get("empresa_nombre", "")), est["empresa"]),
        Paragraph(f"NIT {_esc(CONFIG.get('empresa_nit', ''))}", est["dato"]),
        Paragraph(_esc(CONFIG.get("empresa_direccion", "")), est["dato"]),
        Paragraph(f"Tel. {_esc(CONFIG.get('empresa_telefono', ''))}  |  "
                  f"{_esc(CONFIG.get('empresa_correo', ''))}", est["dato"]),
    ]
    es_cot = bool(factura.get("es_cotizacion"))
    derecha = [
        Paragraph("COTIZACION COMERCIAL" if es_cot else "FACTURA DE VENTA",
                  est["titulo_doc"]),
        Paragraph(_esc(factura["numero"]), est["numero_doc"]),
        Paragraph(f"Fecha: {_esc(fecha_legible(factura.get('fecha')))}", est["dato_der"]),
        (Paragraph(f"Vigencia: {_esc(fecha_legible(factura.get('fecha_vencimiento')))}",
                   est["dato_der"])
         if es_cot and factura.get("fecha_vencimiento") else None),
        Paragraph(f"Estado: {_esc(factura.get('estado', 'Pagada'))}", est["dato_der"]),
    ]
    derecha = [p for p in derecha if p is not None]
    logo = CONFIG.get("empresa_logo", "")
    if logo and os.path.exists(logo):
        try:
            from PIL import Image as PILImage
            with PILImage.open(logo) as im:
                pw, ph = im.size
            alto_img = 16 * MM
            imagen = Image(logo, width=alto_img * pw / ph, height=alto_img)
            izquierda = [imagen] + empresa
        except Exception:  # noqa: BLE001
            izquierda = empresa
    else:
        izquierda = empresa

    if compacto:
        filas = [[izquierda, derecha]]
        tabla = Table(filas, colWidths=_anchos(ancho, [0.55, 0.45]))
        tabla.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return tabla

    franja = Table([[Paragraph(
        f"{_esc(CONFIG.get('empresa_nombre', ''))} - NIT "
        f"{_esc(CONFIG.get('empresa_nit', ''))}", est["encabezado_centro"])]],
        colWidths=[ancho])
    franja.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F2A44")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    filas = [[izquierda, derecha], [franja, ""]]
    tabla = Table(filas, colWidths=_anchos(ancho, [0.58, 0.42]))
    tabla.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("SPAN", (0, 1), (1, 1)),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 1), (-1, 1), 4),
    ]))
    return tabla


def _bloque_cliente(factura: dict, est: dict, ancho: float, compacto: bool) -> Table:
    izquierda = [
        Paragraph("DATOS DEL CLIENTE", est["seccion"]),
        Paragraph(f"<b>Nombre:</b> {_esc(factura.get('cliente_nombre', ''))}", est["dato"]),
        Paragraph(f"<b>Identificacion:</b> {_esc(factura.get('cliente_doc', '') or '-')}",
                  est["dato"]),
        Paragraph(f"<b>Telefono:</b> {_esc(factura.get('cliente_tel', '') or '-')}",
                  est["dato"]),
        Paragraph(f"<b>Direccion:</b> {_esc(factura.get('cliente_dir', '') or '-')}",
                  est["dato"]),
        Paragraph(f"<b>Correo:</b> {_esc(factura.get('cliente_correo', '') or '-')}",
                  est["dato"]),
    ]
    derecha = [
        Paragraph("CONDICIONES", est["seccion"]),
        Paragraph(f"<b>Forma de pago:</b> {_esc(factura.get('forma_pago', ''))}", est["dato"]),
        Paragraph(f"<b>Elaborada por:</b> {_esc(factura.get('usuario', ''))}", est["dato"]),
        Paragraph(f"<b>Documento:</b> {_esc(factura['numero'])}", est["dato"]),
        Paragraph(f"<b>Fecha y hora:</b> {_esc(fecha_legible(factura.get('fecha')))}",
                  est["dato"]),
        Paragraph(f"<b>Ciudad:</b> {_esc(CONFIG.get('empresa_ciudad', ''))}", est["dato"]),
    ]
    tabla = Table([[izquierda, derecha]], colWidths=_anchos(ancho, [0.55, 0.45], 6.0))
    tabla.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F2F5F9")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#C9D2DE")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return tabla


def _bloque_totales(factura: dict, est: dict, ancho: float) -> Table:
    filas = []
    filas.append([Paragraph("Subtotal", est["celda"]),
                  Paragraph(_esc(CONFIG.formatear_moneda(factura.get("subtotal"))),
                            est["celda_der"])])
    if float(factura.get("descuento_valor") or 0):
        etiqueta = "Descuento"
        if float(factura.get("descuento_pct") or 0):
            etiqueta += f" ({CONFIG.formatear_numero(factura['descuento_pct'], 2)} %)"
        filas.append([Paragraph(etiqueta, est["celda"]),
                      Paragraph("- " + _esc(CONFIG.formatear_moneda(
                          factura.get("descuento_valor"))), est["celda_der"])])
    tarifa = float(factura.get("impuesto_tarifa") or 0)
    if float(factura.get("impuesto_valor") or 0) or tarifa:
        filas.append([Paragraph(
            f"{_esc(CONFIG.get('impuesto_nombre', 'IVA'))} "
            f"{CONFIG.formatear_numero(tarifa, 2)} %", est["celda"]),
            Paragraph(_esc(CONFIG.formatear_moneda(factura.get("impuesto_valor"))),
                      est["celda_der"])])
    filas.append([Paragraph("TOTAL A PAGAR", est["total_der"]),
                  Paragraph(_esc(CONFIG.formatear_moneda(factura.get("total"))),
                            est["total_der"])])
    tabla = Table(filas, colWidths=_anchos(ancho, [0.60, 0.40], relleno=6.0))
    estilos_tabla = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    if len(filas) > 1:
        estilos_tabla.append(("LINEABOVE", (0, -1), (-1, -1), 0.8,
                              colors.HexColor("#0F2A44")))
        estilos_tabla.append(("BACKGROUND", (0, -1), (-1, -1),
                              colors.HexColor("#E8EEF6")))
    tabla.setStyle(TableStyle(estilos_tabla))
    return tabla


def _anchos(ancho: float, proporciones: list, relleno: float = 4.0) -> list:
    """Reparte el ancho disponible respetando un minimo por columna."""
    minimo = relleno * 2 + 6
    suma = sum(proporciones) or 1.0
    anchos = [max(ancho * p / suma, minimo) for p in proporciones]
    exceso = sum(anchos) - ancho
    if exceso > 0:
        sobrante = [max(a - minimo, 0) for a in anchos]
        total = sum(sobrante) or 1.0
        anchos = [a - exceso * s / total for a, s in zip(anchos, sobrante)]
    return anchos


def _tabla_detalle(detalle: list, est: dict, ancho: float, mostrar_barras: bool) -> Table:
    cabecera = [
        Paragraph("No.", est["encabezado_centro"]),
        Paragraph("CODIGO DE BARRAS", est["encabezado"]),
        Paragraph("DESCRIPCION DEL PRODUCTO", est["encabezado"]),
        Paragraph("CANT.", est["encabezado_centro"]),
        Paragraph("V. UNITARIO", est["encabezado_der"]),
        Paragraph("V. TOTAL", est["encabezado_der"]),
    ]
    filas = [cabecera]
    for indice, linea in enumerate(detalle, start=1):
        descripcion = _esc(linea.get("descripcion", ""))
        unidad = linea.get("unidad") or "Unidad"
        if float(linea.get("descuento_pct") or 0):
            descripcion += (f"<br/><font size=7 color='#5A6472'>Descuento "
                            f"{CONFIG.formatear_numero(linea['descuento_pct'], 2)} %</font>")
        filas.append([
            Paragraph(str(indice), est["celda_centro"]),
            Paragraph(_esc(linea.get("codigo_barras", "")), est["celda_peq"]),
            Paragraph(f"{descripcion}<br/><font size=7 color='#5A6472'>{_esc(unidad)}</font>",
                      est["celda"]),
            Paragraph(_esc(CONFIG.formatear_numero(linea.get("cantidad"), 2)),
                      est["celda_centro"]),
            Paragraph(_esc(CONFIG.formatear_moneda(linea.get("precio_unitario"))),
                      est["celda_der"]),
            Paragraph(_esc(CONFIG.formatear_moneda(linea.get("total"))), est["celda_der"]),
        ])
    tinta = colors.HexColor("#0F2A44")
    if ancho < 160:
        proporciones = [0.09, 0.20, 0.34, 0.11, 0.13, 0.13]
    else:
        proporciones = [0.055, 0.175, 0.40, 0.085, 0.14, 0.145]
    tabla = Table(filas, colWidths=_anchos(ancho, proporciones), repeatRows=1)
    estilos_tabla = [
        ("BACKGROUND", (0, 0), (-1, 0), tinta),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D2DE")),
        ("BOX", (0, 0), (-1, -1), 0.8, tinta),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in range(1, len(filas)):
        if i % 2 == 0:
            estilos_tabla.append(("BACKGROUND", (0, i), (-1, i),
                                  colors.HexColor("#F7F9FC")))
    tabla.setStyle(TableStyle(estilos_tabla))
    return tabla


def _texto_barras(valor: str, ancho_max: float, alto: float = 10 * MM):
    """Codigo de barras real (Code128) del numero de factura."""
    if not valor:
        return None
    try:
        from reportlab.graphics.barcode import code128
        from reportlab.graphics.shapes import Drawing
        barras = code128.Code128(valor, barHeight=alto, barWidth=0.28 * MM,
                                 humanReadable=True, quiet=True)
        ancho = min(barras.width, ancho_max)
        dibujo = Drawing(ancho, alto + 10)
        dibujo.add(barras)
        return dibujo
    except Exception:  # noqa: BLE001
        return None


def _observaciones(factura: dict, est: dict) -> list:
    bloques = []
    observaciones = (factura.get("observaciones") or "").strip()
    if observaciones:
        bloques.append(Paragraph("OBSERVACIONES", est["seccion"]))
        bloques.append(Paragraph(_esc(observaciones), est["dato"]))
    return bloques


# ------------------------------------------------------------------ factura
def generar_factura_pdf(factura: dict, ruta_salida: str, formato: Optional[str] = None,
                        escala: Optional[float] = None, margenes: Optional[tuple] = None,
                        orientacion: Optional[str] = None,
                        incluir_barras: Optional[bool] = None) -> str:
    """
    Genera la factura en PDF lista para imprimir.
    `escala` en porcentaje (100 = tamano real) y margenes en milimetros.
    """
    formato = formato or CONFIG.get("formato_impresion", "carta")
    orientacion = orientacion or CONFIG.get("orientacion", "vertical")
    escala = float(escala if escala is not None else CONFIG.flotante("escala", 100))
    if margenes:
        margenes_pt = tuple(m * MM for m in margenes)
    else:
        margenes_pt = None
    incluir_barras = (CONFIG.booleano("mostrar_codigo_barras", True)
                      if incluir_barras is None else incluir_barras)
    compacto = es_tirilla(formato)

    os.makedirs(os.path.dirname(os.path.abspath(ruta_salida)), exist_ok=True)
    documento = DocumentoFactura(ruta_salida, formato, escala, margenes_pt, orientacion,
                                 titulo=f"Factura {factura.get('numero', '')}")
    est = estilos(1.0 if not compacto else 0.95, compacto=compacto)
    ancho = documento.width

    elementos: list = []
    elementos.append(_bloque_encabezado(factura, est, ancho, compacto))
    elementos.append(Spacer(1, 5 * MM if not compacto else 3 * MM))
    elementos.append(_bloque_cliente(factura, est, ancho, compacto))
    elementos.append(Spacer(1, 4 * MM if not compacto else 3 * MM))

    detalle = factura.get("detalle") or []
    elementos.append(_tabla_detalle(detalle, est, ancho, incluir_barras))
    elementos.append(Spacer(1, 3 * MM))

    # Total en letras
    if not compacto:
        try:
            from numero_a_letras import numero_a_letras
            letras = numero_a_letras(float(factura.get("total") or 0),
                                     CONFIG.get("moneda_codigo", "COP"))
            elementos.append(Paragraph(
                f"<b>Son:</b> {_esc(letras)}", est["dato"]))
            elementos.append(Spacer(1, 2 * MM))
        except Exception:  # noqa: BLE001
            pass

    observaciones = _observaciones(factura, est)
    totales = _bloque_totales(factura, est, ancho)
    if observaciones:
        grupo = Table([[observaciones, totales]], colWidths=_anchos(ancho, [0.52, 0.48]))
        grupo.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        elementos.append(KeepTogether(grupo))
    else:
        elementos.append(totales)

    elementos.append(Spacer(1, 2 * MM))
    if factura.get("es_cotizacion"):
        if factura.get("condiciones_comerciales"):
            elementos.append(Paragraph(
                f"<b>Condiciones comerciales:</b> "
                f"{_esc(factura.get('condiciones_comerciales'))}", est["dato"]))
    else:
        etiqueta_pago = Paragraph(
            f"Forma de pago: <b>{_esc(factura.get('forma_pago', ''))}</b>", est["dato"])
        elementos.append(etiqueta_pago)

    if incluir_barras and not compacto:
        codigo = _texto_barras(factura.get("numero", ""), ancho * 0.5)
        if codigo is not None:
            elementos.append(Spacer(1, 3 * MM))
            elementos.append(codigo)

    elementos.append(Spacer(1, 4 * MM if not compacto else 3 * MM))
    elementos.append(Paragraph(
        _esc(CONFIG.get("mensaje_agradecimiento", "")), est["centrado_negrita"]))
    if not compacto and ancho > 200:
        elementos.append(Spacer(1, 1 * MM))
        elementos.append(Paragraph(
            f"Documento generado por el Sistema Integral de Facturacion, Ventas e "
            f"Inventario - {_esc(CONFIG.get('empresa_nombre', ''))}", est["centrado_peq"]))
        elementos.append(Spacer(1, 6 * MM))
        firma = Table([["", ""]], colWidths=[ancho * 0.45, ancho * 0.10],
                      rowHeights=[14 * MM])
        firma.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (0, 0), 0.6, colors.HexColor("#5A6472")),
        ]))
        elementos.append(Paragraph("Firma del cliente / Recibido", est["celda_peq"]))

    documento.build(elementos)
    return ruta_salida


def generar_cotizacion_pdf(cotizacion: dict, ruta_salida: str, **kw) -> str:
    """Genera un PDF comercial de cotizacion con logotipo, vigencia y condiciones."""
    copia = dict(cotizacion)
    copia["es_cotizacion"] = True
    copia.setdefault("estado", "Pendiente")
    return generar_factura_pdf(copia, ruta_salida, titulo="Cotizacion comercial", **kw)


# ------------------------------------------------------------ vista previa
def dibujar_vista_previa(factura: dict, ancho: int = 620, formato: Optional[str] = None) -> list:
    """
    Devuelve una lista de imagenes PNG (una por pagina) para la vista previa.
    Se usa cuando no hay visor de PDF disponible en el sistema.
    """
    import tempfile
    import pypdfium2 as pdfium

    carpeta = tempfile.mkdtemp(prefix="vista_factura_")
    pdf = os.path.join(carpeta, "vista.pdf")
    if factura.get("es_cotizacion"):
        generar_cotizacion_pdf(factura, pdf, formato=formato)
    else:
        generar_factura_pdf(factura, pdf, formato=formato)
    imagenes = []
    documento = pdfium.PdfDocument(pdf)
    escala = ancho / 612.0
    for indice in range(len(documento)):
        pagina = documento[indice]
        mapa = pagina.render(scale=max(escala, 0.8))
        ruta_png = os.path.join(carpeta, f"pagina_{indice + 1}.png")
        mapa.to_pil().save(ruta_png)
        imagenes.append(ruta_png)
    return imagenes
