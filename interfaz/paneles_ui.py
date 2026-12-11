# -*- coding: utf-8 -*-
"""Usuarios, bitacora de operaciones, respaldo de informacion y facturas emitidas."""
from __future__ import annotations

import os
from datetime import date, timedelta

from PySide6.QtCore import QDate, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import (Tabla, aviso, boton, confirmar, error, pregunta_texto,
                              titulo_seccion)
from interfaz.facturacion_ui import DialogoVistaPrevia
from interfaz.sistema import abrir_carpeta, informacion_equipo, impresoras_instaladas
from servicios import PERFILES, fecha_legible


# =================================================================== USUARIOS
class DialogoUsuario(QDialog):
    """Alta y edicion de usuarios con su perfil de acceso."""

    def __init__(self, seguridad, usuario: dict = None, parent=None):
        super().__init__(parent)
        self.seguridad = seguridad
        self.usuario_actual = usuario
        self.setWindowTitle("Editar usuario" if usuario else "Registrar usuario")
        self.setMinimumWidth(480)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(20, 18, 20, 18)
        caja.setSpacing(10)

        formulario = QFormLayout()
        formulario.setSpacing(9)
        self.campo_usuario = QLineEdit()
        self.campo_nombre = QLineEdit()
        self.campo_clave = QLineEdit()
        self.campo_clave.setEchoMode(QLineEdit.Password)
        self.campo_clave.setPlaceholderText(
            "Deje vacio para conservar la contrasena actual" if usuario
            else "Minimo 4 caracteres")
        self.combo_perfil = QComboBox()
        for clave, datos in PERFILES.items():
            self.combo_perfil.addItem(datos["etiqueta"], clave)
        self.check_activo = QCheckBox("Usuario activo")
        self.check_activo.setChecked(True)

        formulario.addRow("Nombre de usuario *", self.campo_usuario)
        formulario.addRow("Nombre completo *", self.campo_nombre)
        formulario.addRow("Contrasena", self.campo_clave)
        formulario.addRow("Perfil de acceso", self.combo_perfil)
        formulario.addRow("", self.check_activo)
        caja.addLayout(formulario)

        perfiles_ayuda = QLabel(
            "Administrador: acceso completo al sistema, configuracion y respaldos.\n"
            "Vendedor: facturacion, consulta de productos y clientes.\n"
            "Almacenista: inventario, entradas de mercancia y compras.")
        perfiles_ayuda.setStyleSheet(
            f"color: {E.TEXTO_SUAVE}; font-size: 9pt; background: {E.GRIS_FONDO}; "
            "padding: 8px; border-radius: 6px;")
        perfiles_ayuda.setWordWrap(True)
        caja.addWidget(perfiles_ayuda)

        if usuario:
            self.campo_usuario.setText(usuario["usuario"])
            self.campo_nombre.setText(usuario["nombre"])
            indice = self.combo_perfil.findData(usuario["perfil"])
            self.combo_perfil.setCurrentIndex(max(indice, 0))
            self.check_activo.setChecked(bool(usuario["activo"]))

        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(self.reject)
        guardar = boton("Guardar usuario", "exito")
        guardar.clicked.connect(self._guardar)
        pie.addWidget(cancelar)
        pie.addWidget(guardar)
        caja.addLayout(pie)
        QTimer.singleShot(40, self.campo_usuario.setFocus)

    def _guardar(self) -> None:
        datos = {
            "usuario": self.campo_usuario.text().strip(),
            "nombre": self.campo_nombre.text().strip(),
            "clave": self.campo_clave.text(),
            "perfil": self.combo_perfil.currentData(),
            "activo": self.check_activo.isChecked(),
        }
        try:
            self.seguridad.guardar_usuario(
                datos, self.usuario_actual["id"] if self.usuario_actual else None)
            self.seguridad.registrar(
                self.usuario_actual["usuario"] if self.usuario_actual else datos["usuario"],
                "Actualizacion de usuario" if self.usuario_actual else "Creacion de usuario",
                "SEGURIDAD", f"Usuario {datos['usuario']} perfil {datos['perfil']}")
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.accept()


class PanelUsuarios(QWidget):
    """Administracion de usuarios y perfiles."""

    def __init__(self, seguridad, usuario: str, parent=None):
        super().__init__(parent)
        self.seguridad = seguridad
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)
        principal.addWidget(titulo_seccion("Usuarios del sistema"))
        aviso_perfiles = QLabel(
            "Cada operacion queda registrada con el usuario que la realiza. "
            "Los perfiles definen a que modulos puede entrar cada persona.")
        aviso_perfiles.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9.5pt;")
        aviso_perfiles.setWordWrap(True)
        principal.addWidget(aviso_perfiles)

        self.tabla = Tabla(["Usuario", "Nombre completo", "Perfil", "Estado", "Creado"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.editar())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        nuevo = boton("Registrar usuario")
        nuevo.clicked.connect(self.nuevo)
        editar = boton("Editar usuario", "secundario")
        editar.clicked.connect(self.editar)
        eliminar = boton("Eliminar usuario", "peligro")
        eliminar.clicked.connect(self.eliminar)
        clave = boton("Cambiar contrasena", "secundario")
        clave.clicked.connect(self.cambiar_clave)
        permisos_btn = boton("Permisos por perfil", "secundario")
        permisos_btn.clicked.connect(self.configurar_permisos)
        acciones.addWidget(nuevo)
        acciones.addWidget(editar)
        acciones.addWidget(clave)
        acciones.addWidget(permisos_btn)
        acciones.addWidget(eliminar)
        acciones.addStretch()
        principal.addLayout(acciones)

    def refrescar(self) -> None:
        usuarios = self.seguridad.listar_usuarios()
        self._ids = [u["id"] for u in usuarios]
        self.tabla.cargar(
            [[u["usuario"], u["nombre"],
              PERFILES.get(u["perfil"], {}).get("etiqueta", u["perfil"]),
              "Activo" if u["activo"] else "Inactivo", fecha_legible(u["creado"])]
             for u in usuarios])

    def usuario_seleccionado(self) -> dict:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        return next((u for u in self.seguridad.listar_usuarios()
                     if u["id"] == self._ids[fila]), None)

    def nuevo(self) -> None:
        if DialogoUsuario(self.seguridad, parent=self).exec() == QDialog.Accepted:
            self.refrescar()

    def editar(self) -> None:
        usuario = self.usuario_seleccionado()
        if not usuario:
            aviso(self, "Seleccione un usuario de la lista.")
            return
        if DialogoUsuario(self.seguridad, usuario, parent=self).exec() == QDialog.Accepted:
            self.refrescar()

    def cambiar_clave(self) -> None:
        usuario = self.usuario_seleccionado()
        if not usuario:
            aviso(self, "Seleccione un usuario de la lista.")
            return
        from PySide6.QtWidgets import QInputDialog
        nueva, aceptado = QInputDialog.getText(
            self, "Cambiar contrasena",
            f"Nueva contrasena para {usuario['usuario']}:", QLineEdit.Password)
        if not aceptado or not nueva:
            return
        from servicios import hash_clave
        from database import BD
        BD.ejecutar("UPDATE usuarios SET clave_hash=? WHERE id=?",
                    (hash_clave(nueva), usuario["id"]))
        self.seguridad.registrar(self.usuario, "Cambio de contrasena", "SEGURIDAD",
                                 f"Usuario {usuario['usuario']}")
        aviso(self, "Contrasena actualizada.")

    def eliminar(self) -> None:
        usuario = self.usuario_seleccionado()
        if not usuario:
            aviso(self, "Seleccione un usuario de la lista.")
            return
        if not confirmar(self, f"Desea eliminar el usuario '{usuario['usuario']}'?"):
            return
        try:
            self.seguridad.eliminar_usuario(usuario["id"])
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.seguridad.registrar(self.usuario, "Eliminacion de usuario", "SEGURIDAD",
                                 f"Usuario {usuario['usuario']}")
        self.refrescar()

    def configurar_permisos(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Permisos granulares por perfil")
        dlg.setMinimumWidth(500)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        caja.setContentsMargins(18, 16, 18, 16)
        caja.setSpacing(10)
        caja.addWidget(QLabel(
            "Configure permisos sensibles para Vendedor y Almacenista "
            "(el Administrador siempre tiene acceso total):"))
        filas = [r for r in self.seguridad.listar_permisos()
                 if r["perfil"] != "administrador"]
        checks = []
        for r in filas:
            chk = QCheckBox(f"{r['perfil'].capitalize()}  ·  {r['permiso'].replace('_', ' ')}")
            chk.setChecked(bool(r["permitido"]))
            caja.addWidget(chk)
            checks.append((r["perfil"], r["permiso"], chk))
        pie = QHBoxLayout()
        pie.addStretch()
        cancelar = boton("Cancelar", "secundario")
        cancelar.clicked.connect(dlg.reject)
        guardar = boton("Guardar permisos", "exito")
        def _aplicar():
            for perfil, permiso, chk in checks:
                self.seguridad.guardar_permiso(perfil, permiso, chk.isChecked())
            self.seguridad.registrar(self.usuario, "Actualizacion de permisos", "SEGURIDAD",
                                     "Permisos granulares modificados")
            dlg.accept()
        guardar.clicked.connect(_aplicar)
        pie.addWidget(cancelar)
        pie.addWidget(guardar)
        caja.addLayout(pie)
        dlg.exec()


# ================================================================== HISTORIAL
class PanelHistorial(QWidget):
    """Bitacora de todas las operaciones del sistema."""

    def __init__(self, seguridad, usuario: str, parent=None):
        super().__init__(parent)
        self.seguridad = seguridad
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)
        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por accion, modulo, usuario o detalle...")
        self.busqueda.textChanged.connect(self.refrescar)
        actualizar = boton("Actualizar", "secundario")
        actualizar.clicked.connect(self.refrescar)
        exportar = boton("Exportar historial", "secundario")
        exportar.clicked.connect(self.exportar)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(actualizar)
        filtros.addWidget(exportar)
        principal.addLayout(filtros)

        self.tabla = Tabla(["Fecha", "Usuario", "Accion", "Modulo", "Detalle", "Equipo"])
        principal.addWidget(self.tabla, 1)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        registros = self.seguridad.historial(limite=1000,
                                             filtro=self.busqueda.text().strip())
        self.tabla.cargar([[fecha_legible(r["fecha"]), r["usuario"], r["accion"],
                            r["modulo"], r["detalle"], r["equipo"]] for r in registros])
        self.pie.setText(f"{len(registros)} operaciones registradas")

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        registros = self.seguridad.historial(limite=5000)
        DialogoExportar(self, "Historial de operaciones",
                        ["Fecha", "Usuario", "Accion", "Modulo", "Detalle", "Equipo"],
                        [[r["fecha"], r["usuario"], r["accion"], r["modulo"], r["detalle"],
                          r["equipo"]] for r in registros],
                        subtitulo="Bitacora de operaciones del sistema").exec()


# =================================================================== RESPALDO
class PanelRespaldo(QWidget):
    """Copias de seguridad, restauracion y exportacion completa."""

    def __init__(self, seguridad, usuario: str, parent=None):
        super().__init__(parent)
        self.seguridad = seguridad
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        info = QLabel()
        equipo = informacion_equipo()
        impresoras = impresoras_instaladas()
        info.setText(
            f"Equipo: {equipo['equipo']}  ·  Sistema: {equipo['sistema']}  ·  "
            f"Python {equipo['python']}\n"
            f"Base de datos: {os.path.basename(CONFIG.ruta_bd)}  ·  "
            f"Carpeta de respaldos: {CONFIG.ruta_respaldos}\n"
            f"Impresoras detectadas: "
            + (", ".join(impresoras) if impresoras else "ninguna detectada"))
        info.setStyleSheet(
            f"background: white; border: 1px solid {E.GRIS_BORDE}; border-radius: 8px; "
            "padding: 10px;")
        info.setWordWrap(True)
        principal.addWidget(info)

        acciones = QHBoxLayout()
        crear = boton("Crear copia de seguridad ahora", "exito")
        crear.clicked.connect(self.crear)
        verificar = boton("Verificar integridad", "secundario")
        verificar.clicked.connect(self.verificar)
        restaurar = boton("Restaurar copia seleccionada", "aviso")
        restaurar.clicked.connect(self.restaurar)
        exportar = boton("Exportar toda la informacion (ZIP)", "secundario")
        exportar.clicked.connect(self.exportar_todo)
        abrir = boton("Abrir carpeta de respaldos", "secundario")
        abrir.clicked.connect(lambda: abrir_carpeta(CONFIG.ruta_respaldos))
        acciones.addWidget(crear)
        acciones.addWidget(verificar)
        acciones.addWidget(restaurar)
        acciones.addWidget(exportar)
        acciones.addWidget(abrir)
        acciones.addStretch()
        principal.addLayout(acciones)

        principal.addWidget(titulo_seccion("Copias de seguridad disponibles"))
        self.tabla = Tabla(["Archivo", "Fecha", "Tipo", "Integridad", "Tamano"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.restaurar())
        principal.addWidget(self.tabla, 1)

        advertencia = QLabel(
            "Restaurar una copia reemplaza la informacion actual. El sistema guarda "
            "automaticamente una copia de la base antes de restaurar.")
        advertencia.setStyleSheet(f"color: {E.AMBAR}; font-size: 9pt;")
        advertencia.setWordWrap(True)
        principal.addWidget(advertencia)

    def refrescar(self) -> None:
        from respaldo import listar_respaldos
        respaldos = listar_respaldos()
        self._rutas = [r["ruta"] for r in respaldos]
        self.tabla.cargar([[r["archivo"], r["fecha"], r.get("tipo", "Manual"),
                            "OK" if r.get("integridad_ok", True) else "Verificar",
                            f"{r['tamano'] / 1024:.0f} KB"] for r in respaldos])

    def crear(self) -> None:
        from respaldo import crear_respaldo
        datos = crear_respaldo(tipo="Manual", usuario=self.usuario)
        self.seguridad.registrar(self.usuario, "Copia de seguridad", "RESPALDO",
                                 datos["archivo"])
        self.refrescar()
        aviso(self, f"Copia de seguridad creada:\n{datos['ruta']}\n\n"
                    f"Integridad: {'OK' if datos.get('integridad_ok') else 'Revisar'}\n"
                    f"Tamano: {datos['tamano'] / 1024:.0f} KB")

    def verificar(self) -> None:
        fila = self.tabla.currentRow()
        from respaldo import verificar_integridad_archivo
        if fila >= 0 and fila < len(self._rutas):
            ruta = self._rutas[fila]
            ok = verificar_integridad_archivo(ruta)
            aviso(self, f"Archivo: {os.path.basename(ruta)}\n"
                        f"Resultado PRAGMA integrity_check: {'OK (Integro)' if ok else 'FALLO'}")
        else:
            ok = verificar_integridad_archivo(CONFIG.ruta_bd)
            aviso(self, f"Base activa: {os.path.basename(CONFIG.ruta_bd)}\n"
                        f"Resultado PRAGMA integrity_check: {'OK (Integro)' if ok else 'FALLO'}")

    def restaurar(self) -> None:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._rutas):
            aviso(self, "Seleccione la copia de seguridad que desea restaurar.")
            return
        if not confirmar(self, "Se reemplazara la informacion actual con esta copia.\n\n"
                               "Desea continuar?", "Restaurar copia de seguridad"):
            return
        from respaldo import restaurar_respaldo
        try:
            restaurar_respaldo(self._rutas[fila])
        except Exception as fallo:  # noqa: BLE001
            error(self, f"No se pudo restaurar:\n{fallo}")
            return
        self.seguridad.registrar(self.usuario, "Restauracion de copia", "RESPALDO",
                                 os.path.basename(self._rutas[fila]))
        aviso(self, "Copia restaurada. Cierre y vuelva a abrir el sistema para "
                    "trabajar con la informacion restaurada.")
        self.refrescar()

    def exportar_todo(self) -> None:
        from respaldo import exportar_todo as exportar
        sugerido = os.path.join(os.path.expanduser("~"), "respaldo_sistema.zip")
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar informacion", sugerido,
                                              "Archivo ZIP (*.zip)")
        if not ruta:
            return
        try:
            exportar(ruta)
        except Exception as fallo:  # noqa: BLE001
            error(self, f"No se pudo exportar:\n{fallo}")
            return
        self.seguridad.registrar(self.usuario, "Exportacion completa", "RESPALDO", ruta)
        aviso(self, f"Informacion exportada en:\n{ruta}")


# ============================================================== FACTURAS EMITIDAS
class PanelFacturas(QWidget):
    """Consulta, reimpresion y anulacion de facturas anteriores."""

    def __init__(self, ventas, usuario: str, parent=None):
        super().__init__(parent)
        self.ventas = ventas
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        filtros = QHBoxLayout()
        self.combo_periodo = QComboBox()
        self.combo_periodo.addItems(["Hoy", "Ultimos 7 dias", "Este mes", "Mes anterior",
                                     "Este ano", "Personalizado"])
        self.combo_periodo.currentIndexChanged.connect(self._cambio_periodo)
        self.desde = QDateEdit()
        self.desde.setCalendarPopup(True)
        self.desde.setDisplayFormat("dd/MM/yyyy")
        self.hasta = QDateEdit()
        self.hasta.setCalendarPopup(True)
        self.hasta.setDisplayFormat("dd/MM/yyyy")
        hoy = QDate.currentDate()
        self.desde.setDate(QDate(hoy.year(), hoy.month(), 1))
        self.hasta.setDate(hoy)
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Numero, cliente, identificacion o usuario...")
        self.busqueda.textChanged.connect(self.refrescar)
        filtros.addWidget(self.combo_periodo)
        filtros.addWidget(QLabel("Desde"))
        filtros.addWidget(self.desde)
        filtros.addWidget(QLabel("Hasta"))
        filtros.addWidget(self.hasta)
        filtros.addWidget(self.busqueda, 2)
        buscar = boton("Buscar")
        buscar.clicked.connect(self.refrescar)
        filtros.addWidget(buscar)
        principal.addLayout(filtros)

        self.tabla = Tabla(["Numero", "Fecha", "Cliente", "Identificacion", "Subtotal",
                            "Descuento", "Impuesto", "Total", "Pagos", "Estado",
                            "Estado DIAN", "Usuario"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_factura())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        ver = boton("Ver e imprimir factura", "secundario")
        ver.clicked.connect(self.ver_factura)
        reimprimir = boton("Reimprimir", "secundario")
        reimprimir.clicked.connect(self.reimprimir)
        devolver = boton("Devolucion parcial / total", "aviso")
        devolver.clicked.connect(self.devolver)
        anular = boton("Anular factura", "peligro")
        anular.clicked.connect(self.anular)
        exportar = boton("Exportar facturas", "secundario")
        exportar.clicked.connect(self.exportar)
        acciones.addWidget(ver)
        acciones.addWidget(reimprimir)
        acciones.addWidget(devolver)
        acciones.addWidget(anular)
        acciones.addStretch()
        acciones.addWidget(exportar)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)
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
        if self.isVisible():
            self.refrescar()

    def refrescar(self) -> None:
        facturas = self.ventas.listar(
            desde=self.desde.date().toString("yyyy-MM-dd"),
            hasta=self.hasta.date().toString("yyyy-MM-dd"),
            filtro=self.busqueda.text().strip(), limite=2000)
        self._ids = [f["id"] for f in facturas]
        filas = []
        for factura in facturas:
            estado = "ANULADA" if factura["anulada"] else factura["estado"]
            pagos_txt = factura.get("pagos_resumen") or factura["forma_pago"]
            estado_dian = factura.get("estado_dian") or "Pendiente de emision"
            filas.append([factura["numero"], fecha_legible(factura["fecha"]),
                          factura["cliente_nombre"], factura["cliente_doc"],
                          factura["subtotal"], factura["descuento_valor"],
                          factura["impuesto_valor"], factura["total"],
                          pagos_txt, estado, estado_dian, factura["usuario"]])

        def color_estado(valor, fila):
            return E.ROJO if valor == "ANULADA" else None

        self.tabla.cargar(filas, formato={4: "moneda", 5: "moneda", 6: "moneda",
                                          7: "moneda"},
                          colorear={9: color_estado})
        valida = sum(float(f["total"]) for f in facturas if not f["anulada"])
        anuladas = sum(float(f["total"]) for f in facturas if f["anulada"])
        self.pie.setText(
            f"{len(facturas)} facturas  ·  Total valido {CONFIG.formatear_moneda(valida)}"
            f"  ·  Anulado {CONFIG.formatear_moneda(anuladas)}")

    def factura_actual(self) -> dict:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        return self.ventas.obtener_factura(self._ids[fila])

    def ver_factura(self) -> None:
        factura = self.factura_actual()
        if not factura:
            aviso(self, "Seleccione una factura de la lista.")
            return
        DialogoVistaPrevia(factura, parent=self).exec()

    def reimprimir(self) -> None:
        self.ver_factura()

    def devolver(self) -> None:
        factura = self.factura_actual()
        if not factura:
            aviso(self, "Seleccione una factura.")
            return
        if factura["anulada"]:
            aviso(self, "No se puede devolver una factura anulada.")
            return
        from PySide6.QtWidgets import QDoubleSpinBox
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Devolucion sobre factura {factura['numero']}")
        dlg.setMinimumWidth(680)
        dlg.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(dlg)
        caja.setContentsMargins(16, 14, 16, 14)
        caja.setSpacing(10)
        caja.addWidget(QLabel(
            f"Cliente: {factura['cliente_nombre']}  ·  Total: "
            f"{CONFIG.formatear_moneda(factura['total'])}\n"
            "Indique la cantidad a devolver por cada producto (0 = no devolver):"))
        form = QFormLayout()
        controles = []
        for det in factura.get("detalle", []):
            sp = QDoubleSpinBox()
            sp.setRange(0, float(det["cantidad"]))
            sp.setDecimals(2)
            sp.setValue(0)
            form.addRow(
                f"{det['descripcion']} (facturado: {det['cantidad']})", sp)
            controles.append((det["producto_id"], sp))
        caja.addLayout(form)
        motivo = QLineEdit()
        motivo.setPlaceholderText("Motivo de la devolucion")
        reint_caja = QCheckBox("Registrar egreso en sesion de caja abierta (si aplica)")
        reint_caja.setChecked(True)
        caja.addWidget(motivo)
        caja.addWidget(reint_caja)
        pie = QHBoxLayout()
        pie.addStretch()
        can = boton("Cancelar", "secundario")
        can.clicked.connect(dlg.reject)
        ok = boton("Confirmar devolucion", "aviso")
        def _ok():
            items = [{"producto_id": pid, "cantidad": sp.value()}
                     for pid, sp in controles if sp.value() > 0]
            if not items:
                aviso(dlg, "Indique al menos una cantidad a devolver.")
                return
            try:
                res = self.ventas.registrar_devolucion(
                    factura["id"], items, self.usuario,
                    motivo.text().strip() or "Devolucion cliente",
                    reintegrar_caja=reint_caja.isChecked())
            except Exception as exc:  # noqa: BLE001
                error(dlg, str(exc))
                return
            aviso(dlg, f"Devolucion {res['numero']} registrada por "
                       f"{CONFIG.formatear_moneda(res['total'])}.\n"
                       "El stock fue reintegrado al inventario.")
            dlg.accept()
        ok.clicked.connect(_ok)
        pie.addWidget(can)
        pie.addWidget(ok)
        caja.addLayout(pie)
        if dlg.exec() == QDialog.Accepted:
            self.refrescar()

    def anular(self) -> None:
        factura = self.factura_actual()
        if not factura:
            aviso(self, "Seleccione una factura de la lista.")
            return
        if factura["anulada"]:
            aviso(self, "Esta factura ya esta anulada.")
            return
        motivo = pregunta_texto(self, "Anular factura",
                                f"Motivo de la anulacion de la factura "
                                f"{factura['numero']}:")
        if not motivo:
            return
        if not confirmar(self, "Se devolveran los productos al inventario y la factura "
                               "quedara anulada.\n\nDesea continuar?"):
            return
        try:
            self.ventas.anular_factura(factura["id"], self.usuario, motivo)
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.ventas.bd.ejecutar(
            "INSERT INTO historial(fecha, usuario, accion, modulo, detalle) "
            "VALUES(datetime('now','localtime'),?,?,?,?)",
            (self.usuario, "Anulacion de factura", "FACTURACION",
             f"{factura['numero']}: {motivo}"))
        self.refrescar()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        facturas = self.ventas.listar(
            desde=self.desde.date().toString("yyyy-MM-dd"),
            hasta=self.hasta.date().toString("yyyy-MM-dd"), limite=5000)
        DialogoExportar(self, "Facturas emitidas",
                        ["Numero", "Fecha", "Cliente", "Identificacion", "Subtotal",
                         "Descuento", "Impuesto", "Total", "Forma de pago", "Estado"],
                        [[f["numero"], f["fecha"], f["cliente_nombre"], f["cliente_doc"],
                          f["subtotal"], f["descuento_valor"], f["impuesto_valor"],
                          f["total"], f["forma_pago"],
                          "Anulada" if f["anulada"] else f["estado"]] for f in facturas],
                        subtitulo="Facturas emitidas en el periodo").exec()
