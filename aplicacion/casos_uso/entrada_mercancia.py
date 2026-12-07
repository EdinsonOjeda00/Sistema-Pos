# -*- coding: utf-8 -*-
"""Caso de uso: ingresar mercancia al inventario."""
from __future__ import annotations

from dataclasses import dataclass, field

from dominio.dinero import Dinero
from dominio.errores import ErrorNoEncontrado, ErrorValidacion


@dataclass
class LineaEntrada:
    """Una linea escaneada lista para ingresar."""

    producto_id: int
    cantidad: float
    costo_unitario: float = 0
    observacion: str = ""


@dataclass
class ComandoEntrada:
    """Datos de la entrada de mercancia."""

    lineas: list = field(default_factory=list)
    referencia: str = ""
    origen: str = "ENTRADA"
    observacion: str = ""


class EntradaMercancia:
    """Aplica una entrada y devuelve el resultado por linea."""

    def __init__(self, productos, movimientos, unidad=None, bitacora=None):
        self.productos = productos
        self.movimientos = movimientos
        self.unidad = unidad
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoEntrada, usuario: str = "") -> list:
        self._validar(comando)
        self._iniciar()
        try:
            resultados = [self._aplicar(linea, comando, usuario)
                          for linea in comando.lineas]
            self._confirmar()
        except Exception:
            self._revertir()
            raise
        self._anotar(resultados, usuario)
        return resultados

    def _validar(self, comando) -> None:
        if not comando.lineas:
            raise ErrorValidacion("No hay productos escaneados para ingresar.")
        for linea in comando.lineas:
            if linea.cantidad <= 0:
                raise ErrorValidacion(
                    "Todas las cantidades ingresadas deben ser mayores que cero.")

    def _aplicar(self, linea, comando, usuario) -> dict:
        producto = self.productos.obtener(linea.producto_id)
        if producto is None:
            raise ErrorNoEncontrado("El producto con id " + str(linea.producto_id)
                                    + " no existe en el catalogo.")
        self.movimientos.registrar_entrada(
            producto_id=producto.id,
            cantidad=linea.cantidad,
            costo=Dinero.desde(linea.costo_unitario or producto.costo.valor),
            tipo="ENTRADA",
            referencia=comando.referencia or "Entrada de mercancia",
            origen=comando.origen,
            usuario=usuario,
            observacion=linea.observacion or comando.observacion)
        return {"producto_id": producto.id, "nombre": producto.nombre,
                "cantidad": linea.cantidad,
                "saldo": self.productos.obtener(producto.id).stock}

    def _iniciar(self) -> None:
        if self.unidad is not None:
            self.unidad.iniciar()

    def _confirmar(self) -> None:
        if self.unidad is not None:
            self.unidad.confirmar()

    def _revertir(self) -> None:
        if self.unidad is not None:
            self.unidad.revertir()

    def _anotar(self, resultados, usuario) -> None:
        if self.bitacora is None:
            return
        detalle = ", ".join(r["nombre"] + " x " + f"{r['cantidad']:.2f}"
                            for r in resultados[:5])
        self.bitacora.registrar(usuario, "Entrada de mercancia", "INVENTARIO",
                                str(len(resultados)) + " productos - " + detalle)
