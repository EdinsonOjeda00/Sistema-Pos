# -*- coding: utf-8 -*-
"""Modulos de clientes y proveedores con sus historiales."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QTabWidget, QVBoxLayout, QWidget)

from config import CONFIG
from interfaz import estilo as E
from interfaz.comunes import (Tabla, aviso, boton, confirmar, error, titulo_seccion)
from interfaz.facturacion_ui import DialogoCliente
from interfaz.compras_ui import DialogoProveedor
from servicios import fecha_legible


class PanelClientes(QWidget):
    """Base de datos de clientes con historial de ventas y facturas."""

    def __init__(self, terceros, ventas, usuario: str, parent=None):
        super().__init__(parent)
        self.terceros = terceros
        self.ventas = ventas
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por nombre, identificacion, telefono o correo...")
        self.busqueda.textChanged.connect(self.refrescar)
        nuevo = boton("Registrar cliente")
        nuevo.clicked.connect(self.nuevo)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(nuevo)
        principal.addLayout(filtros)

        self.tabla = Tabla(["Identificacion", "Nombre", "Telefono", "Correo", "Ciudad",
                            "Tipo", "Compras", "Total comprado", "Saldo pendiente"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_historial())
        self.tabla.itemSelectionChanged.connect(self._seleccion)
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        editar = boton("Editar cliente", "secundario")
        editar.clicked.connect(self.editar)
        historial = boton("Ver historial de compras y facturas", "secundario")
        historial.clicked.connect(self.ver_historial)
        eliminar = boton("Eliminar", "peligro")
        eliminar.clicked.connect(self.eliminar)
        exportar = boton("Exportar clientes", "secundario")
        exportar.clicked.connect(self.exportar)
        acciones.addWidget(editar)
        acciones.addWidget(historial)
        acciones.addWidget(eliminar)
        acciones.addStretch()
        acciones.addWidget(exportar)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        clientes = self.terceros.listar_clientes(self.busqueda.text().strip())
        self._ids = [c["id"] for c in clientes]
        filas = []
        for cliente in clientes:
            estado = self.terceros.estado_cuenta_cliente(cliente["id"])
            filas.append([cliente["identificacion"] or "-", cliente["nombre"],
                          cliente["telefono"] or "-", cliente["correo"] or "-",
                          cliente["ciudad"] or "-", cliente["tipo"],
                          estado["cantidad"], estado["total"], estado["saldo"]])
        self.tabla.cargar(filas, formato={6: "entero", 7: "moneda", 8: "moneda"})
        total = sum(f[7] for f in filas)
        self.pie.setText(f"{len(clientes)} clientes registrados  ·  "
                         f"Ventas acumuladas {CONFIG.formatear_moneda(total)}")

    def _seleccion(self) -> None:
        pass

    def cliente_actual(self) -> dict:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        return self.terceros.obtener_cliente(self._ids[fila])

    def nuevo(self) -> None:
        dialogo = DialogoCliente(self.terceros, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()

    def editar(self) -> None:
        cliente = self.cliente_actual()
        if not cliente:
            aviso(self, "Seleccione un cliente de la lista.")
            return
        dialogo = DialogoCliente(self.terceros, cliente, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()

    def eliminar(self) -> None:
        cliente = self.cliente_actual()
        if not cliente:
            aviso(self, "Seleccione un cliente de la lista.")
            return
        if not confirmar(self, f"Desea eliminar el cliente '{cliente['nombre']}'?"):
            return
        try:
            self.terceros.eliminar_cliente(cliente["id"])
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.refrescar()

    def ver_historial(self) -> None:
        cliente = self.cliente_actual()
        if not cliente:
            aviso(self, "Seleccione un cliente de la lista.")
            return
        DialogoHistorialCliente(self.terceros, self.ventas, cliente, parent=self).exec()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        clientes = self.terceros.listar_clientes()
        filas = []
        for cliente in clientes:
            estado = self.terceros.estado_cuenta_cliente(cliente["id"])
            filas.append([cliente["identificacion"], cliente["nombre"], cliente["telefono"],
                          cliente["correo"], cliente["ciudad"], cliente["tipo"],
                          estado["cantidad"], estado["total"], estado["saldo"]])
        DialogoExportar(self, "Clientes registrados",
                        ["Identificacion", "Nombre", "Telefono", "Correo", "Ciudad",
                         "Tipo", "Facturas", "Total comprado", "Saldo pendiente"],
                        filas, subtitulo="Base de datos de clientes").exec()


class DialogoHistorialCliente(QDialog):
    """Historial de compras, facturas y saldo del cliente."""

    def __init__(self, terceros, ventas, cliente: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Historial del cliente {cliente['nombre']}")
        self.resize(1000, 620)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 14, 16, 14)
        caja.setSpacing(10)

        titulo = QLabel(cliente["nombre"])
        titulo.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(titulo)
        detalle = QLabel(
            f"Identificacion: {cliente['identificacion'] or '-'}  ·  "
            f"Telefono: {cliente['telefono'] or '-'}  ·  "
            f"Correo: {cliente['correo'] or '-'}  ·  "
            f"Direccion: {cliente['direccion'] or '-'}")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        detalle.setWordWrap(True)
        caja.addWidget(detalle)

        estado = terceros.estado_cuenta_cliente(cliente["id"])
        resumen = QLabel(
            f"Facturas: {estado['cantidad']}  ·  Total comprado: "
            f"{CONFIG.formatear_moneda(estado['total'])}  ·  "
            f"Saldo pendiente por credito: {CONFIG.formatear_moneda(estado['saldo'])}")
        resumen.setStyleSheet(f"font-size: 11pt; font-weight: 700; color: {E.VERDE};")
        caja.addWidget(resumen)
        caja.addSpacing(4)

        pestanas = QTabWidget()
        tabla = Tabla(["Factura", "Fecha", "Subtotal", "Impuesto", "Total",
                       "Forma de pago", "Estado", "Usuario"])
        filas = [[f["numero"], fecha_legible(f["fecha"]), f["subtotal"],
                  f["impuesto_valor"], f["total"], f["forma_pago"],
                  "Anulada" if f["anulada"] else f["estado"], f["usuario"]]
                 for f in estado["facturas"]]
        tabla.cargar(filas, formato={2: "moneda", 3: "moneda", 4: "moneda"})
        pestanas.addTab(tabla, "Compras y facturas")

        tabla_cot = Tabla(["Cotizacion", "Fecha", "Vigencia", "Total", "Estado", "Usuario"])
        tabla_cot.cargar(
            [[c["numero"], fecha_legible(c["fecha"]), fecha_legible(c["fecha_vencimiento"]),
              c["total"], c["estado"], c["usuario"]]
             for c in estado.get("cotizaciones", [])],
            formato={3: "moneda"})
        pestanas.addTab(tabla_cot, "Cotizaciones")
        caja.addWidget(pestanas, 1)

        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(self.accept)
        pie = QHBoxLayout()
        pie.addStretch()
        pie.addWidget(cerrar)
        caja.addLayout(pie)


class PanelProveedores(QWidget):
    """Base de datos de proveedores con su historial de compras."""

    def __init__(self, terceros, compras, usuario: str, parent=None):
        super().__init__(parent)
        self.terceros = terceros
        self.compras = compras
        self.usuario = usuario
        self._construir()
        self.refrescar()

    def _construir(self) -> None:
        principal = QVBoxLayout(self)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(10)

        filtros = QHBoxLayout()
        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar por nombre, NIT, contacto o correo...")
        self.busqueda.textChanged.connect(self.refrescar)
        nuevo = boton("Registrar proveedor")
        nuevo.clicked.connect(self.nuevo)
        filtros.addWidget(self.busqueda, 3)
        filtros.addWidget(nuevo)
        principal.addLayout(filtros)

        self.tabla = Tabla(["Identificacion", "Proveedor", "Contacto", "Telefono",
                            "Correo", "Ciudad", "Productos", "Compras", "Total comprado"])
        self.tabla.cellDoubleClicked.connect(lambda *_: self.ver_historial())
        principal.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        editar = boton("Editar proveedor", "secundario")
        editar.clicked.connect(self.editar)
        historial = boton("Historial de compras y productos", "secundario")
        historial.clicked.connect(self.ver_historial)
        eliminar = boton("Eliminar", "peligro")
        eliminar.clicked.connect(self.eliminar)
        exportar = boton("Exportar proveedores", "secundario")
        exportar.clicked.connect(self.exportar)
        acciones.addWidget(editar)
        acciones.addWidget(historial)
        acciones.addWidget(eliminar)
        acciones.addStretch()
        acciones.addWidget(exportar)
        principal.addLayout(acciones)

        self.pie = QLabel()
        self.pie.setStyleSheet(f"color: {E.TEXTO_SUAVE}; font-size: 9pt;")
        principal.addWidget(self.pie)

    def refrescar(self) -> None:
        proveedores = self.terceros.listar_proveedores(self.busqueda.text().strip())
        self._ids = [p["id"] for p in proveedores]
        filas = []
        for proveedor in proveedores:
            historial = self.terceros.historial_proveedor(proveedor["id"])
            filas.append([proveedor["identificacion"] or "-", proveedor["nombre"],
                          proveedor["contacto"] or "-", proveedor["telefono"] or "-",
                          proveedor["correo"] or "-", proveedor["ciudad"] or "-",
                          proveedor["productos"], len(historial["compras"]),
                          historial["total"]])
        self.tabla.cargar(filas, formato={6: "entero", 7: "entero", 8: "moneda"})
        total = sum(f[8] for f in filas)
        self.pie.setText(f"{len(proveedores)} proveedores  ·  Compras acumuladas "
                         f"{CONFIG.formatear_moneda(total)}")

    def proveedor_actual(self) -> dict:
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._ids):
            return None
        return self.terceros.obtener_proveedor(self._ids[fila])

    def nuevo(self) -> None:
        dialogo = DialogoProveedor(self.terceros, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()

    def editar(self) -> None:
        proveedor = self.proveedor_actual()
        if not proveedor:
            aviso(self, "Seleccione un proveedor de la lista.")
            return
        dialogo = DialogoProveedor(self.terceros, proveedor, parent=self)
        if dialogo.exec() == QDialog.Accepted:
            self.refrescar()

    def eliminar(self) -> None:
        proveedor = self.proveedor_actual()
        if not proveedor:
            aviso(self, "Seleccione un proveedor de la lista.")
            return
        if not confirmar(self, f"Desea eliminar el proveedor '{proveedor['nombre']}'?"):
            return
        try:
            self.terceros.eliminar_proveedor(proveedor["id"])
        except Exception as fallo:  # noqa: BLE001
            error(self, str(fallo))
            return
        self.refrescar()

    def ver_historial(self) -> None:
        proveedor = self.proveedor_actual()
        if not proveedor:
            aviso(self, "Seleccione un proveedor de la lista.")
            return
        DialogoHistorialProveedor(self.terceros, proveedor, parent=self).exec()

    def exportar(self) -> None:
        from interfaz.reportes_ui import DialogoExportar
        proveedores = self.terceros.listar_proveedores()
        filas = []
        for proveedor in proveedores:
            historial = self.terceros.historial_proveedor(proveedor["id"])
            filas.append([proveedor["identificacion"], proveedor["nombre"],
                          proveedor["contacto"], proveedor["telefono"],
                          proveedor["correo"], proveedor["ciudad"],
                          proveedor["productos"], len(historial["compras"]),
                          historial["total"]])
        DialogoExportar(self, "Proveedores registrados",
                        ["Identificacion", "Proveedor", "Contacto", "Telefono", "Correo",
                         "Ciudad", "Productos", "Compras", "Total comprado"],
                        filas, subtitulo="Base de datos de proveedores").exec()


class DialogoHistorialProveedor(QDialog):
    """Compras realizadas y productos suministrados por el proveedor."""

    def __init__(self, terceros, proveedor: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Historial del proveedor {proveedor['nombre']}")
        self.resize(1000, 620)
        self.setStyleSheet(E.HOJA)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 14, 16, 14)
        caja.setSpacing(10)

        titulo = QLabel(proveedor["nombre"])
        titulo.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {E.AZUL};")
        caja.addWidget(titulo)
        detalle = QLabel(
            f"Identificacion: {proveedor['identificacion'] or '-'}  ·  "
            f"Contacto: {proveedor['contacto'] or '-'}  ·  "
            f"Telefono: {proveedor['telefono'] or '-'}  ·  "
            f"Correo: {proveedor['correo'] or '-'}")
        detalle.setStyleSheet(f"color: {E.TEXTO_SUAVE};")
        detalle.setWordWrap(True)
        caja.addWidget(detalle)

        historial = terceros.historial_proveedor(proveedor["id"])
        resumen = QLabel(f"Compras registradas: {len(historial['compras'])}  ·  "
                         f"Total comprado: {CONFIG.formatear_moneda(historial['total'])}  ·  "
                         f"Productos suministrados: {len(historial['productos'])}")
        resumen.setStyleSheet(f"font-size: 11pt; font-weight: 700; color: {E.VERDE};")
        caja.addWidget(resumen)

        pestanas = QTabWidget()
        tabla_compras = Tabla(["Numero", "Fecha", "Factura proveedor", "Subtotal",
                               "Total", "Forma de pago"])
        tabla_compras.cargar(
            [[c["numero"], fecha_legible(c["fecha"]), c["factura_proveedor"],
              c["subtotal"], c["total"], c["forma_pago"]] for c in historial["compras"]],
            formato={3: "moneda", 4: "moneda"})
        pestanas.addTab(tabla_compras, "Compras")

        tabla_productos = Tabla(["Codigo", "Producto", "Categoria", "Existencia",
                                 "Costo", "Precio"])
        tabla_productos.cargar(
            [[p["codigo_barras"], p["nombre"], p["categoria"], p["stock"], p["costo"],
              p["precio_venta"]] for p in historial["productos"]],
            formato={3: "numero", 4: "moneda", 5: "moneda"})
        pestanas.addTab(tabla_productos, "Productos que suministra")

        tabla_precios = Tabla(["Compra", "Fecha", "Codigo", "Producto", "Cantidad",
                               "Costo unitario", "Total"])
        tabla_precios.cargar(
            [[h["numero"], fecha_legible(h["fecha"]), h["codigo_barras"],
              h["descripcion"], h["cantidad"], h["costo_unitario"], h["total"]]
             for h in historial.get("precios_historicos", [])],
            formato={4: "numero", 5: "moneda", 6: "moneda"})
        pestanas.addTab(tabla_precios, "Precios historicos")
        caja.addWidget(pestanas, 1)

        cerrar = boton("Cerrar", "secundario")
        cerrar.clicked.connect(self.accept)
        pie = QHBoxLayout()
        pie.addStretch()
        pie.addWidget(cerrar)
        caja.addLayout(pie)
