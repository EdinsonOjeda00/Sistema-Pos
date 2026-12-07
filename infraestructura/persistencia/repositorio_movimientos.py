# -*- coding: utf-8 -*-
"""
Repositorio de movimientos de inventario.

Es el unico que mueve el stock: aplica el movimiento y el saldo en la misma
operacion, de modo que el inventario nunca queda descuadrado respecto de su
historial.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.errores import ErrorNoEncontrado, ErrorStockInsuficiente
from dominio.inventario import Movimiento
from infraestructura.persistencia.mapeadores import movimiento_desde_fila


class RepositorioMovimientosSqlite:
    """Registra entradas, salidas y ajustes, y mantiene el stock."""

    def __init__(self, conexion, productos):
        self.conexion = conexion
        self.productos = productos

    def registrar(self, movimiento: Movimiento) -> Movimiento:
        movimiento.validar()
        producto = self.productos.obtener(movimiento.producto_id)
        if producto is None:
            raise ErrorNoEncontrado("El producto " + str(movimiento.producto_id)
                                    + " no existe en el catalogo.")
        saldo = producto.stock + movimiento.cantidad
        if saldo < 0:
            raise ErrorStockInsuficiente(producto.nombre, f"{producto.stock:.2f}",
                                         f"{abs(movimiento.cantidad):.2f}")
        self._insertar(movimiento, saldo)
        self.productos.actualizar_stock(movimiento.producto_id, saldo)
        movimiento.saldo_resultante = saldo
        return movimiento

    def registrar_entrada(self, producto_id: int, cantidad: float, costo: Dinero,
                          tipo: str = "ENTRADA", referencia: str = "",
                          origen: str = "ENTRADA", origen_id: Optional[int] = None,
                          usuario: str = "", observacion: str = "") -> Movimiento:
        return self.registrar(Movimiento(
            producto_id=producto_id, tipo=tipo, cantidad=abs(cantidad),
            costo_unitario=Dinero.desde(costo), referencia=referencia,
            origen=origen, origen_id=origen_id, usuario=usuario,
            observacion=observacion, fecha=datetime.now()))

    def registrar_salida(self, producto_id: int, cantidad: float, costo: Dinero,
                         referencia: str = "", origen: str = "VENTA",
                         origen_id: Optional[int] = None, usuario: str = "",
                         observacion: str = "") -> Movimiento:
        return self.registrar(Movimiento(
            producto_id=producto_id, tipo="SALIDA", cantidad=-abs(cantidad),
            costo_unitario=Dinero.desde(costo), referencia=referencia,
            origen=origen, origen_id=origen_id, usuario=usuario,
            observacion=observacion, fecha=datetime.now()))

    def registrar_ajuste(self, producto_id: int, diferencia: float, costo: Dinero,
                         referencia: str = "", usuario: str = "",
                         observacion: str = "") -> Movimiento:
        return self.registrar(Movimiento(
            producto_id=producto_id, tipo="AJUSTE", cantidad=diferencia,
            costo_unitario=Dinero.desde(costo), referencia=referencia,
            origen="INVENTARIO", usuario=usuario, observacion=observacion,
            fecha=datetime.now()))

    def _insertar(self, movimiento: Movimiento, saldo: float) -> None:
        self.conexion.ejecutar(
            "INSERT INTO movimientos(fecha, producto_id, tipo, cantidad, saldo, "
            "costo_unitario, referencia, origen, origen_id, usuario, observacion) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ((movimiento.fecha or datetime.now()).strftime("%Y-%m-%d %H:%M:%S"),
             movimiento.producto_id, movimiento.tipo, movimiento.cantidad, saldo,
             movimiento.costo_unitario.valor, movimiento.referencia,
             movimiento.origen, movimiento.origen_id, movimiento.usuario,
             movimiento.observacion))

    def listar(self, producto_id: Optional[int] = None, limite: int = 300,
               tipo: str = "", desde: str = "", hasta: str = "") -> list:
        sql = "SELECT * FROM movimientos WHERE 1=1"
        params: list = []
        if producto_id:
            sql += " AND producto_id=?"
            params.append(producto_id)
        if tipo and tipo != "Todos":
            sql += " AND tipo=?"
            params.append(tipo)
        if desde:
            sql += " AND date(fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(fecha) <= date(?)"
            params.append(hasta)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return [movimiento_desde_fila(f) for f in self.conexion.consultar(sql, params)]

    def total_unidades(self) -> float:
        return float(self.conexion.escalar(
            "SELECT COALESCE(SUM(stock),0) FROM productos WHERE activo=1", (), 0.0))
