# -*- coding: utf-8 -*-
"""
Conexion a SQLite y unidad de trabajo.

La conexion es un detalle de infraestructura: nadie fuera de esta capa la ve.
La unidad de trabajo agrupa escrituras en una transaccion, que es lo que
necesita facturacion para no dejar una factura sin su movimiento.
"""
from __future__ import annotations

import os
import sqlite3
from typing import Optional


class ConexionSqlite:
    """Envoltura sobre sqlite3: conexion unica, filas como diccionarios."""

    def __init__(self, ruta: str):
        self.ruta = ruta
        os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
        self._cnx: Optional[sqlite3.Connection] = None

    @property
    def cnx(self) -> sqlite3.Connection:
        if self._cnx is None:
            self._cnx = sqlite3.connect(self.ruta)
            self._cnx.row_factory = sqlite3.Row
            self._cnx.execute("PRAGMA foreign_keys = ON")
        return self._cnx

    def consultar(self, sql: str, params=()) -> list:
        return [dict(f) for f in self.cnx.execute(sql, tuple(params)).fetchall()]

    def consultar_uno(self, sql: str, params=()):
        fila = self.cnx.execute(sql, tuple(params)).fetchone()
        return dict(fila) if fila else None

    def escalar(self, sql: str, params=(), defecto=0):
        fila = self.cnx.execute(sql, tuple(params)).fetchone()
        if not fila:
            return defecto
        valor = fila[0]
        return defecto if valor is None else valor

    def ejecutar(self, sql: str, params=(), confirmar: bool = True) -> sqlite3.Cursor:
        """
        Ejecuta una escritura.

        `confirmar=False` deja la operacion dentro de la transaccion que haya
        abierta; lo usa la unidad de trabajo, que es quien decide cuando
        confirmar. Sin transaccion abierta se confirma de inmediato.
        """
        cursor = self.cnx.execute(sql, tuple(params))
        if confirmar and not self.cnx.in_transaction:
            self.cnx.commit()
        return cursor

    def cerrar(self) -> None:
        if self._cnx is not None:
            self._cnx.commit()
            self._cnx.close()
            self._cnx = None


class UnidadDeTrabajoSqlite:
    """
    Transaccion sobre la conexion compartida.

    Mientras esta abierta, las escrituras no confirman por su cuenta: se
    aplican al final con `confirmar()` o se descartan con `revertir()`.
    """

    def __init__(self, conexion: ConexionSqlite):
        self.conexion = conexion
        self._abierta = False

    @property
    def abierta(self) -> bool:
        return self._abierta

    def iniciar(self) -> None:
        if not self._abierta:
            cnx = self.conexion.cnx
            if not cnx.in_transaction:
                cnx.execute("BEGIN IMMEDIATE")
            self._abierta = True

    def confirmar(self) -> None:
        if self._abierta:
            self.conexion.cnx.commit()
            self._abierta = False

    def revertir(self) -> None:
        if self._abierta:
            self.conexion.cnx.rollback()
            self._abierta = False
