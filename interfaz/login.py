# -*- coding: utf-8 -*-
"""Ventana de acceso al sistema."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import boton, campo, error
from servicios import Seguridad


class DialogoLogin(QDialog):
    """Pide usuario y contrasena. Devuelve el usuario autenticado."""

    def __init__(self, seguridad: Seguridad, parent=None):
        super().__init__(parent)
        self.seguridad = seguridad
        self.usuario = None
        self.intentos = 0
        self.setWindowTitle("Acceso al sistema")
        self.setFixedSize(880, 520)
        self.setStyleSheet(E.HOJA)
        self._construir()

    def _construir(self) -> None:
        principal = QHBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(0)

        # Panel izquierdo de marca
        marca = QFrame()
        marca.setObjectName("panelLateral")
        marca.setFixedWidth(400)
        caja_marca = QVBoxLayout(marca)
        caja_marca.setContentsMargins(34, 46, 34, 34)
        caja_marca.addStretch()
        titulo = QLabel("Sistema Integral de\nFacturacion, Ventas\ne Inventario")
        titulo.setStyleSheet("color: white; font-size: 20pt; font-weight: 800;")
        titulo.setWordWrap(True)
        caja_marca.addWidget(titulo)
        caja_marca.addSpacing(10)
        subtitulo = QLabel(
            "Aires acondicionados, refrigeracion,\nrepuestos, herramientas y ferreteria")
        subtitulo.setStyleSheet("color: #A8C0DA; font-size: 10.5pt;")
        caja_marca.addWidget(subtitulo)
        caja_marca.addSpacing(26)
        for linea in ("Ingreso de mercancia por codigo de barras",
                      "Facturacion rapida y descuento automatico de inventario",
                      "Impresion en laser, inyeccion y tiquetera POS",
                      "Reportes de ventas, utilidad e inventario"):
            punto = QLabel("•  " + linea)
            punto.setStyleSheet("color: #CFE0F0; font-size: 9.5pt; padding: 3px 0;")
            punto.setWordWrap(True)
            caja_marca.addWidget(punto)
        caja_marca.addStretch()
        version = QLabel("Version 1.0  ·  Funciona sin conexion a internet")
        version.setStyleSheet("color: #7E9BBD; font-size: 8.5pt;")
        caja_marca.addWidget(version)

        # Panel derecho del formulario
        derecho = QWidget()
        derecho.setStyleSheet("background: white;")
        caja = QVBoxLayout(derecho)
        caja.setContentsMargins(48, 48, 48, 48)
        caja.addStretch()

        encabezado = QLabel("Iniciar sesion")
        encabezado.setStyleSheet(f"font-size: 17pt; font-weight: 800; color: {E.AZUL};")
        caja.addWidget(encabezado)
        pie = QLabel("Ingrese sus credenciales para continuar.")
        pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 10pt;")
        caja.addWidget(pie)
        caja.addSpacing(24)

        self.campo_usuario = QLineEdit()
        self.campo_usuario.setPlaceholderText("Nombre de usuario")
        self.campo_usuario.setText("admin")
        self.campo_clave = QLineEdit()
        self.campo_clave.setPlaceholderText("Contrasena")
        self.campo_clave.setEchoMode(QLineEdit.Password)
        caja.addWidget(campo("USUARIO", self.campo_usuario))
        caja.addSpacing(12)
        caja.addWidget(campo("CONTRASENA", self.campo_clave))
        caja.addSpacing(6)

        self.pista = QLabel()
        self.pista.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 8.5pt;")
        self.pista.setWordWrap(True)
        caja.addWidget(self.pista)
        self._pista_inicial()

        caja.addSpacing(18)
        self.boton_entrar = boton("Entrar al sistema")
        self.boton_entrar.setMinimumHeight(42)
        self.boton_entrar.clicked.connect(self._entrar)
        caja.addWidget(self.boton_entrar)

        salir = boton("Salir", "secundario")
        salir.setMinimumHeight(38)
        salir.clicked.connect(self.reject)
        caja.addWidget(salir)
        caja.addStretch()

        principal.addWidget(marca)
        principal.addWidget(derecho, 1)
        self.campo_clave.returnPressed.connect(self._entrar)
        self.campo_usuario.returnPressed.connect(self.campo_clave.setFocus)
        self.campo_clave.setFocus()

    def _pista_inicial(self) -> None:
        usuarios = self.seguridad.listar_usuarios()
        if not usuarios:
            self.pista.setText("")
            return
        nombres = ", ".join(u["usuario"] for u in usuarios[:4])
        self.pista.setText(f"Usuarios registrados: {nombres}. "
                           "El usuario inicial es admin con la contrasena admin123.")

    def _entrar(self) -> None:
        usuario = self.campo_usuario.text().strip()
        clave = self.campo_clave.text()
        if not usuario or not clave:
            error(self, "Ingrese el usuario y la contrasena.")
            return
        fila = self.seguridad.autenticar(usuario, clave)
        if not fila:
            self.intentos += 1
            self.campo_clave.clear()
            self.campo_clave.setFocus()
            self.seguridad.registrar(usuario, "Acceso fallido", "SEGURIDAD",
                                     f"Intento {self.intentos} con clave incorrecta")
            error(self, "Usuario o contrasena incorrectos.")
            return
        self.usuario = fila
        self.seguridad.registrar(fila["usuario"], "Inicio de sesion", "SEGURIDAD",
                                 f"Perfil {fila['perfil']}")
        self.accept()
