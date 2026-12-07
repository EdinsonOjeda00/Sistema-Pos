# -*- coding: utf-8 -*-
"""Hoja de estilo y paleta de la aplicacion de escritorio."""
from __future__ import annotations

AZUL = "#0F2A44"
AZUL_CLARO = "#1B4B7A"
ACENTO = "#2E86DE"
VERDE = "#1E8E5A"
AMBAR = "#C77700"
ROJO = "#B3261E"
GRIS_FONDO = "#EEF2F7"
GRIS_BORDE = "#D3DCE7"
TEXTO = "#1C2530"
TEXTO_SUAVE = "#5A6472"

HOJA = f"""
* {{
    font-family: "Segoe UI", "Noto Sans", "DejaVu Sans", Arial, sans-serif;
    font-size: 10.5pt;
    color: {TEXTO};
}}
QWidget#raiz, QMainWindow {{ background: {GRIS_FONDO}; }}

QFrame#panelLateral {{
    background: {AZUL};
    border: none;
}}
QLabel#marcaTitulo {{
    color: white; font-size: 13pt; font-weight: 700; padding: 14px 12px 2px 14px;
}}
QLabel#marcaSubtitulo {{
    color: #A8C0DA; font-size: 8.5pt; padding: 0 12px 12px 14px;
}}
QLabel#usuarioActivo {{
    color: #CFE0F0; font-size: 9pt; padding: 8px 14px 12px 14px;
}}

QPushButton#menu {{
    background: transparent; color: #D6E3F0; border: none;
    text-align: left; padding: 11px 16px; font-size: 10.5pt; border-radius: 0;
}}
QPushButton#menu:hover {{ background: {AZUL_CLARO}; color: white; }}
QPushButton#menu:checked {{
    background: {ACENTO}; color: white; font-weight: 700;
    border-left: 4px solid #FFFFFF;
}}

QFrame#barraSuperior {{
    background: white; border-bottom: 1px solid {GRIS_BORDE};
}}
QLabel#tituloModulo {{
    font-size: 14pt; font-weight: 700; color: {AZUL}; padding: 10px 0 10px 16px;
}}
QLabel#subtituloModulo {{ color: {TEXTO_SUAVE}; font-size: 9pt; padding-left: 16px; }}

QFrame#tarjeta {{
    background: white; border: 1px solid {GRIS_BORDE}; border-radius: 10px;
}}
QFrame#franja {{ background: white; border: 1px solid {GRIS_BORDE}; border-radius: 10px; }}
QLabel#kpiTitulo {{ color: {TEXTO_SUAVE}; font-size: 9pt; font-weight: 600; }}
QLabel#kpiValor {{ color: {AZUL}; font-size: 18pt; font-weight: 700; }}
QLabel#kpiDetalle {{ color: {TEXTO_SUAVE}; font-size: 8.5pt; }}
QLabel#seccionTitulo {{
    font-size: 11pt; font-weight: 700; color: {AZUL}; padding: 4px 0 6px 0;
}}

QPushButton {{
    background: {AZUL}; color: white; border: none; border-radius: 6px;
    padding: 8px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: {AZUL_CLARO}; }}
QPushButton:pressed {{ background: #0A1F33; }}
QPushButton:disabled {{ background: #B7C3D1; color: #EEF2F7; }}
QPushButton#secundario {{
    background: white; color: {AZUL}; border: 1px solid {GRIS_BORDE};
}}
QPushButton#secundario:hover {{ background: {GRIS_FONDO}; }}
QPushButton#exito {{ background: {VERDE}; }}
QPushButton#exito:hover {{ background: #17734A; }}
QPushButton#peligro {{ background: {ROJO}; }}
QPushButton#peligro:hover {{ background: #8E1E18; }}
QPushButton#aviso {{ background: {AMBAR}; }}
QPushButton#aviso:hover {{ background: #A36200; }}
QPushButton#enlace {{
    background: transparent; color: {ACENTO}; border: none; padding: 2px 4px;
    text-decoration: underline; font-weight: 500;
}}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QDateEdit {{
    background: white; border: 1px solid {GRIS_BORDE}; border-radius: 6px;
    padding: 6px 8px; selection-background-color: {ACENTO};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus, QDateEdit:focus {{
    border: 1px solid {ACENTO};
}}
QLineEdit#escaner {{
    font-size: 15pt; font-weight: 700; color: {AZUL};
    border: 2px solid {ACENTO}; padding: 9px 10px; background: #F6FAFF;
}}
QLineEdit#escanerFactura {{
    font-size: 19pt; font-weight: 700; color: {VERDE};
    border: 2px solid {VERDE}; padding: 11px 12px; background: #F4FCF8;
}}
QLineEdit#totalGrande {{
    font-size: 22pt; font-weight: 700; color: {VERDE};
    border: 1px solid {GRIS_BORDE}; background: white; padding: 6px 10px;
}}
QLineEdit[error="true"] {{ border: 2px solid {ROJO}; background: #FFF5F5; }}

QTableWidget, QTableView {{
    background: white; alternate-background-color: #F7F9FC;
    gridline-color: {GRIS_BORDE}; border: 1px solid {GRIS_BORDE}; border-radius: 8px;
    selection-background-color: {ACENTO}; selection-color: white;
}}
QHeaderView::section {{
    background: {AZUL}; color: white; padding: 7px 6px; border: none;
    font-weight: 600; font-size: 9.5pt;
}}
QTableWidget::item {{ padding: 4px; }}

QTabWidget::pane {{ border: 1px solid {GRIS_BORDE}; border-radius: 8px; background: white; }}
QTabBar::tab {{
    background: #DCE5EF; color: {AZUL}; padding: 8px 18px; border-top-left-radius: 6px;
    border-top-right-radius: 6px; margin-right: 2px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {ACENTO}; color: white; }}

QGroupBox {{
    border: 1px solid {GRIS_BORDE}; border-radius: 8px; margin-top: 14px;
    background: white; padding: 10px;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {AZUL};
    font-weight: 700;
}}

QScrollBar:vertical {{ background: {GRIS_FONDO}; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #B7C3D1; border-radius: 6px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ background: {GRIS_FONDO}; height: 12px; }}
QScrollBar::handle:horizontal {{ background: #B7C3D1; border-radius: 6px; min-width: 30px; }}

QStatusBar {{ background: white; border-top: 1px solid {GRIS_BORDE}; color: {TEXTO_SUAVE}; }}
QMessageBox {{ background: white; }}
QSplitter::handle {{ background: {GRIS_BORDE}; }}
QCheckBox, QRadioButton {{ spacing: 7px; }}
QListWidget {{
    background: white; border: 1px solid {GRIS_BORDE}; border-radius: 8px; padding: 4px;
}}
QListWidget::item {{ padding: 7px 8px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {ACENTO}; color: white; }}
QProgressBar {{
    border: 1px solid {GRIS_BORDE}; border-radius: 6px; background: white;
    text-align: center; height: 16px;
}}
QProgressBar::chunk {{ background: {ACENTO}; border-radius: 5px; }}
"""


def aplicar(app) -> None:
    app.setStyleSheet(HOJA)
