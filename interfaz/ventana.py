# -*- coding: utf-8 -*-
"""Ventana principal: navegacion lateral, modulos y barra de estado."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget, QStatusBar,
                               QVBoxLayout, QWidget)

from config import CONFIG
from database import BD
from interfaz import estilo as E
from interfaz.comunes import aviso, boton, confirmar
from interfaz.configuracion_ui import PanelConfiguracion
from interfaz.facturacion_ui import PanelFacturacion
from interfaz.compras_ui import PanelCompras
from interfaz.inventario_ui import PanelInventario, PanelEntradaMercancia
from interfaz.paneles_ui import (PanelFacturas, PanelHistorial, PanelRespaldo,
                                 PanelUsuarios)
from interfaz.reportes_ui import PanelReportes
from interfaz.tablero_ui import PanelTablero
from interfaz.terceros_ui import PanelClientes, PanelProveedores
from servicios import (Compras, Inventario, PERFILES, Seguridad, Terceros, Ventas,
                       fecha_legible)

MODULOS = [
    ("panel", "Tablero", "Panel principal del negocio"),
    ("facturacion", "Facturacion", "Venta rapida por codigo de barras"),
    ("entrada", "Entrada de mercancia", "Ingreso de inventario escaneando"),
    ("inventario", "Inventario", "Catalogo, existencias y movimientos"),
    ("facturas", "Facturas emitidas", "Consulta, reimpresion y anulacion"),
    ("compras", "Compras", "Recepcion de mercancia de proveedores"),
    ("clientes", "Clientes", "Base de datos e historial de compras"),
    ("proveedores", "Proveedores", "Base de datos e historial de compras"),
    ("reportes", "Reportes", "Ventas, utilidad, inventario y exportacion"),
    ("usuarios", "Usuarios", "Perfiles de acceso y contrasenas"),
    ("historial", "Historial", "Bitacora de todas las operaciones"),
    ("respaldo", "Respaldos", "Copias de seguridad y exportacion"),
    ("configuracion", "Configuracion", "Empresa, impuestos, documentos e impresion"),
]

PERMISOS_POR_PERFIL = {
    "administrador": [clave for clave, _, _ in MODULOS],
    "vendedor": ["panel", "facturacion", "inventario", "facturas", "clientes",
                 "reportes"],
    "almacenista": ["panel", "entrada", "inventario", "compras", "proveedores",
                    "reportes", "historial"],
}


class VentanaPrincipal(QMainWindow):
    """Contenedor principal con el menu lateral y los paneles de trabajo."""

    def __init__(self, usuario: dict):
        super().__init__()
        self.usuario = usuario
        self.nombre_usuario = usuario["usuario"]
        self.perfil = usuario["perfil"]
        self.permisos = PERMISOS_POR_PERFIL.get(self.perfil, ["panel"])

        # Contenedor de dependencias: lo usan los paneles ya migrados. Convive
        # con la capa de servicios antigua mientras se migra panel por panel.
        self.contenedor = self._armar_contenedor()

        self.seguridad = Seguridad()
        self.inventario = Inventario()
        self.ventas = Ventas(inventario=self.inventario)
        self.compras = Compras(inventario=self.inventario)
        self.terceros = Terceros()

        self.botones = {}
        self.paneles = {}
        self.setWindowTitle(
            f"{CONFIG.get('empresa_nombre', 'Sistema Integral')}  ·  "
            f"Sistema de Facturacion, Ventas e Inventario")
        self.resize(1440, 900)
        self.setMinimumSize(1180, 720)
        self._construir()
        self._construir_menu()
        self.mostrar_modulo("facturacion" if "facturacion" in self.permisos else "panel")
        self._reloj()
        self.temporizador = QTimer(self)
        self.temporizador.timeout.connect(self._reloj)
        self.temporizador.start(30000)

    # ---------------------------------------------------------- contenedor
    @staticmethod
    def _armar_contenedor():
        """Arma el contenedor de dependencias sobre la misma base del sistema.

        `crear_esquema=False` porque la base ya existe y `database.BD` es quien
        la crea: el contenedor se conecta a la misma ruta, no a otra.
        """
        import os

        from config import CONFIG
        from contenedor import Ajustes, Contenedor

        ajustes = Ajustes(
            nombre=CONFIG.get("empresa_nombre", ""),
            nit=CONFIG.get("empresa_nit", ""),
            direccion=CONFIG.get("empresa_direccion", ""),
            telefono=CONFIG.get("empresa_telefono", ""),
            correo=CONFIG.get("empresa_correo", ""),
            ciudad=CONFIG.get("empresa_ciudad", ""),
            logo=CONFIG.get("empresa_logo", ""))
        return Contenedor(os.path.dirname(os.path.abspath(CONFIG.ruta_bd)),
                          ajustes=ajustes, crear_esquema=False)

    # ----------------------------------------------------------- estructura
    def _construir(self) -> None:
        central = QWidget()
        central.setObjectName("raiz")
        self.setCentralWidget(central)
        principal = QHBoxLayout(central)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(0)

        # Menu lateral
        self.lateral = QFrame()
        self.lateral.setObjectName("panelLateral")
        self.lateral.setFixedWidth(232)
        caja_lateral = QVBoxLayout(self.lateral)
        caja_lateral.setContentsMargins(0, 0, 0, 0)
        caja_lateral.setSpacing(0)

        titulo = QLabel("SISTEMA INTEGRAL")
        titulo.setObjectName("marcaTitulo")
        subtitulo = QLabel("Facturacion · Ventas · Inventario")
        subtitulo.setObjectName("marcaSubtitulo")
        subtitulo.setWordWrap(True)
        caja_lateral.addWidget(titulo)
        caja_lateral.addWidget(subtitulo)

        caja_lateral.addWidget(self._separador())

        self.contenedor_botones = QVBoxLayout()
        self.contenedor_botones.setContentsMargins(0, 6, 0, 6)
        self.contenedor_botones.setSpacing(0)
        caja_lateral.addLayout(self.contenedor_botones)
        caja_lateral.addStretch()

        caja_lateral.addWidget(self._separador())
        info_usuario = QLabel(
            f"{self.usuario['nombre']}\n"
            f"{PERFILES.get(self.perfil, {}).get('etiqueta', self.perfil)}  ·  "
            f"{self.nombre_usuario}")
        info_usuario.setObjectName("usuarioActivo")
        info_usuario.setWordWrap(True)
        caja_lateral.addWidget(info_usuario)

        cerrar = QPushButton("Cerrar sesion")
        cerrar.setObjectName("menu")
        cerrar.setCursor(Qt.PointingHandCursor)
        cerrar.clicked.connect(self.cerrar_sesion)
        caja_lateral.addWidget(cerrar)

        salir = QPushButton("Salir del sistema")
        salir.setObjectName("menu")
        salir.setCursor(Qt.PointingHandCursor)
        salir.clicked.connect(self.close)
        caja_lateral.addWidget(salir)
        caja_lateral.addSpacing(10)

        principal.addWidget(self.lateral)

        # Area de trabajo
        derecha = QWidget()
        caja_derecha = QVBoxLayout(derecha)
        caja_derecha.setContentsMargins(0, 0, 0, 0)
        caja_derecha.setSpacing(0)

        barra = QFrame()
        barra.setObjectName("barraSuperior")
        caja_barra = QHBoxLayout(barra)
        caja_barra.setContentsMargins(0, 0, 16, 0)
        caja_barra.setSpacing(10)
        textos = QVBoxLayout()
        textos.setContentsMargins(0, 6, 0, 6)
        self.titulo_modulo = QLabel("Tablero")
        self.titulo_modulo.setObjectName("tituloModulo")
        self.subtitulo_modulo = QLabel("")
        self.subtitulo_modulo.setObjectName("subtituloModulo")
        textos.addWidget(self.titulo_modulo)
        textos.addWidget(self.subtitulo_modulo)
        caja_barra.addLayout(textos)
        caja_barra.addStretch()

        self.etiqueta_alerta = QLabel("")
        self.etiqueta_alerta.setStyleSheet(
            f"background: #FFF4E5; color: {E.AMBAR}; border-radius: 6px; "
            "padding: 6px 10px; font-weight: 700;")
        caja_barra.addWidget(self.etiqueta_alerta)

        self.etiqueta_reloj = QLabel("")
        self.etiqueta_reloj.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        caja_barra.addWidget(self.etiqueta_reloj)

        recargar = boton("Actualizar datos", "secundario")
        recargar.clicked.connect(self.refrescar_modulo)
        caja_barra.addWidget(recargar)

        caja_derecha.addWidget(barra)

        self.pila = QStackedWidget()
        caja_derecha.addWidget(self.pila, 1)
        principal.addWidget(derecha, 1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(
            "Sistema listo. Pulse F1 para ayuda rapida de atajos de teclado.")

    @staticmethod
    def _separador() -> QFrame:
        linea = QFrame()
        linea.setFixedHeight(1)
        linea.setStyleSheet("background: #1B4B7A;")
        return linea

    def _construir_menu(self) -> None:
        grupo = QButtonGroup(self)
        grupo.setExclusive(True)
        for clave, titulo, descripcion in MODULOS:
            if clave not in self.permisos:
                continue
            b = QPushButton(f"  {titulo}")
            b.setObjectName("menu")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(descripcion)
            b.clicked.connect(lambda _=False, c=clave: self.mostrar_modulo(c))
            grupo.addButton(b)
            self.botones[clave] = b
            self.contenedor_botones.addWidget(b)

    # ------------------------------------------------------- crear paneles
    def _crear_panel(self, clave: str):
        if clave in self.paneles:
            return self.paneles[clave]
        if clave == "panel":
            # Tablero migrado al contenedor: recibe los servicios ya armados.
            panel = PanelTablero(self.contenedor, self.usuario["nombre"])
            panel.abrir_modulo.connect(self.mostrar_modulo)
        elif clave == "facturacion":
            panel = PanelFacturacion(self.ventas, self.inventario, self.terceros,
                                     self.nombre_usuario)
            panel.venta_guardada.connect(self._venta_guardada)
            panel.recargar_clientes()
        elif clave == "entrada":
            panel = PanelEntradaMercancia(self.inventario, self.nombre_usuario)
            panel.cambio.connect(self._inventario_cambiado)
        elif clave == "inventario":
            panel = PanelInventario(self.inventario, self.nombre_usuario)
        elif clave == "facturas":
            panel = PanelFacturas(self.ventas, self.nombre_usuario)
        elif clave == "compras":
            panel = PanelCompras(self.compras, self.inventario, self.terceros,
                                 self.nombre_usuario)
            panel.cambio.connect(self._inventario_cambiado)
        elif clave == "clientes":
            panel = PanelClientes(self.terceros, self.ventas, self.nombre_usuario)
        elif clave == "proveedores":
            panel = PanelProveedores(self.terceros, self.compras, self.nombre_usuario)
        elif clave == "reportes":
            panel = PanelReportes(self.ventas, self.inventario, self.compras,
                                  self.nombre_usuario)
        elif clave == "usuarios":
            panel = PanelUsuarios(self.seguridad, self.nombre_usuario)
        elif clave == "historial":
            panel = PanelHistorial(self.seguridad, self.nombre_usuario)
        elif clave == "respaldo":
            panel = PanelRespaldo(self.seguridad, self.nombre_usuario)
        elif clave == "configuracion":
            panel = PanelConfiguracion(self.seguridad, self.nombre_usuario,
                                       al_guardar=self._configuracion_cambiada)
        else:
            panel = QLabel("Modulo no disponible")
        self.paneles[clave] = panel
        self.pila.addWidget(panel)
        return panel

    # ------------------------------------------------------------ navegacion
    def mostrar_modulo(self, clave: str) -> None:
        if clave not in self.permisos:
            aviso(self, "Su perfil no tiene acceso a este modulo.")
            return
        panel = self._crear_panel(clave)
        self.pila.setCurrentWidget(panel)
        for clave_boton, b in self.botones.items():
            b.setChecked(clave_boton == clave)
        for clave_modulo, titulo, descripcion in MODULOS:
            if clave_modulo == clave:
                self.titulo_modulo.setText(titulo)
                self.subtitulo_modulo.setText(descripcion)
                break
        if hasattr(panel, "refrescar"):
            try:
                panel.refrescar()
            except Exception:  # noqa: BLE001
                pass
        self._actualizar_alertas()

    def refrescar_modulo(self) -> None:
        panel = self.pila.currentWidget()
        if hasattr(panel, "refrescar"):
            try:
                panel.refrescar()
            except Exception:  # noqa: BLE001
                pass
        self._actualizar_alertas()

    def _venta_guardada(self) -> None:
        for clave in ("panel", "facturas", "inventario"):
            panel = self.paneles.get(clave)
            if panel is not None and hasattr(panel, "refrescar"):
                try:
                    panel.refrescar()
                except Exception:  # noqa: BLE001
                    pass
        panel_facturacion = self.paneles.get("facturacion")
        if panel_facturacion is not None:
            panel_facturacion.recargar_clientes()
        self._actualizar_alertas()

    def _inventario_cambiado(self) -> None:
        for clave in ("panel", "inventario", "compras"):
            panel = self.paneles.get(clave)
            if panel is not None and hasattr(panel, "refrescar"):
                try:
                    panel.refrescar()
                except Exception:  # noqa: BLE001
                    pass
        self._actualizar_alertas()

    def _configuracion_cambiada(self) -> None:
        self.setWindowTitle(
            f"{CONFIG.get('empresa_nombre', 'Sistema Integral')}  ·  "
            f"Sistema de Facturacion, Ventas e Inventario")
        self.statusBar().showMessage("Configuracion actualizada.", 6000)

    def _actualizar_alertas(self) -> None:
        bajas = len(self.inventario.stock_bajo())
        agotados = len(self.inventario.agotados())
        if bajas or agotados:
            self.etiqueta_alerta.setText(
                f"Alerta: {bajas} por agotarse  ·  {agotados} agotados")
            self.etiqueta_alerta.setVisible(True)
        else:
            self.etiqueta_alerta.setVisible(False)

    def _reloj(self) -> None:
        self.etiqueta_reloj.setText(fecha_legible(
            __import__("servicios").ahora()))

    # -------------------------------------------------------------- sesion
    def cerrar_sesion(self) -> None:
        if confirmar(self, "Desea cerrar la sesion actual?"):
            self.seguridad.registrar(self.nombre_usuario, "Cierre de sesion",
                                     "SEGURIDAD", "Sesion finalizada")
            self.reiniciar = True
            self._cerrar_contenedor()
            BD.cerrar()
            self.close()

    def _cerrar_contenedor(self) -> None:
        """Cierra la conexion del contenedor si llego a abrirse."""
        try:
            self.contenedor.cerrar()
        except Exception:  # noqa: BLE001
            pass

    def closeEvent(self, evento):  # noqa: N802
        if not getattr(self, "reiniciar", False):
            if not confirmar(self, "Desea salir del sistema?"):
                evento.ignore()
                return
            self.seguridad.registrar(self.nombre_usuario, "Salida del sistema",
                                     "SEGURIDAD", "Aplicacion cerrada")
        self._cerrar_contenedor()
        BD.cerrar()
        evento.accept()
