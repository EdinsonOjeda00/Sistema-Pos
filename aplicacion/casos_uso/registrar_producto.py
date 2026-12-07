# -*- coding: utf-8 -*-
"""Caso de uso: registrar o modificar un producto del catalogo."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorDuplicado, ErrorValidacion
from dominio.productos import Producto


@dataclass
class ComandoRegistrarProducto:
    """Datos que llegan de la pantalla para dar de alta un producto."""

    codigo_barras: str
    nombre: str
    descripcion: str = ""
    categoria: str = "General"
    marca: str = ""
    referencia: str = ""
    unidad: str = "Unidad"
    costo: float = 0
    precio_venta: float = 0
    impuesto_tarifa: float = 19.0
    stock_inicial: float = 0
    stock_minimo: float = 5
    ubicacion: str = ""
    proveedor_id: Optional[int] = None
    producto_id: Optional[int] = None


class RegistrarProducto:
    """Crea un producto nuevo o actualiza uno existente."""

    def __init__(self, repositorio, movimientos=None, bitacora=None):
        self.repositorio = repositorio
        self.movimientos = movimientos
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoRegistrarProducto, usuario: str = "") -> Producto:
        """
        Da de alta o modifica un producto.

        En un alta, la existencia inicial se aplica con el movimiento INICIAL y
        no en el INSERT: una sola vez, y con su registro para auditoria.
        """
        producto = self._construir(comando)
        producto.validar()
        self._verificar_codigo_libre(producto)
        if not comando.producto_id:
            self._exigir_destino_de_la_carga(comando)
            producto.stock = 0.0
        guardado = self.repositorio.guardar(producto)
        self._registrar_carga_inicial(guardado, comando, usuario)
        self._anotar_en_bitacora(guardado, comando, usuario)
        return guardado

    def _exigir_destino_de_la_carga(self, comando) -> None:
        """Sin repositorio de movimientos no habria donde dejar la carga."""
        if comando.stock_inicial and self.movimientos is None:
            raise ErrorValidacion(
                "No se puede registrar una existencia inicial sin el historial "
                "de movimientos: el caso de uso lo necesita para dejarla "
                "registrada.")

    def _construir(self, comando) -> Producto:
        return Producto(
            id=comando.producto_id,
            codigo_barras=comando.codigo_barras.strip(),
            nombre=comando.nombre.strip(),
            descripcion=comando.descripcion,
            categoria=comando.categoria or "General",
            marca=comando.marca,
            referencia=comando.referencia,
            unidad=comando.unidad,
            costo=Dinero.desde(comando.costo),
            precio_venta=Dinero.desde(comando.precio_venta),
            impuesto_tarifa=comando.impuesto_tarifa,
            stock=comando.stock_inicial,
            stock_minimo=comando.stock_minimo,
            ubicacion=comando.ubicacion,
            proveedor_id=comando.proveedor_id)

    def _verificar_codigo_libre(self, producto: Producto) -> None:
        if self.repositorio.existe_codigo(producto.codigo_barras, producto.id):
            raise ErrorDuplicado("El codigo de barras " + str(producto.codigo_barras)
                                 + " ya esta asignado a otro producto.")

    def _registrar_carga_inicial(self, producto, comando, usuario) -> None:
        if comando.producto_id or not comando.stock_inicial or self.movimientos is None:
            return
        self.movimientos.registrar_entrada(
            producto_id=producto.id, cantidad=comando.stock_inicial,
            costo=producto.costo, tipo="INICIAL",
            referencia="Carga inicial de catalogo", origen="INVENTARIO",
            usuario=usuario, observacion="Existencia inicial al crear el producto")
        actualizado = self.repositorio.obtener(producto.id)
        if actualizado is not None:
            producto.stock = actualizado.stock

    def _anotar_en_bitacora(self, producto, comando, usuario) -> None:
        if self.bitacora is None:
            return
        accion = "Producto modificado" if comando.producto_id else "Producto creado"
        self.bitacora.registrar(usuario, accion, "INVENTARIO",
                                producto.codigo_barras + " " + producto.nombre)
