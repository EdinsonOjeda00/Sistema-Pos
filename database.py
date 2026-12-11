# -*- coding: utf-8 -*-
"""
Capa de acceso a datos. Usa SQLite (incluido en Python, sin instalaciones).
Todas las operaciones de inventario y facturacion se ejecutan dentro de
transacciones para que el stock nunca quede descuadrado.
"""
from __future__ import annotations

import os
import sqlite3
import shutil
from datetime import datetime, date, timedelta
from typing import Any, Iterable, Optional

from config import CONFIG
from infraestructura.persistencia import esquema

ESQUEMA = esquema.SENTENCIAS


class BaseDatos:
    """Envoltura delgada sobre sqlite3 con utilidades de consulta."""

    def __init__(self, ruta: Optional[str] = None):
        self.ruta = ruta or CONFIG.ruta_bd
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        self._cnx: Optional[sqlite3.Connection] = None

    # -------------------------------------------------------- conexion
    @property
    def cnx(self) -> sqlite3.Connection:
        if self._cnx is None:
            self._cnx = sqlite3.connect(self.ruta)
            self._cnx.row_factory = sqlite3.Row
            self._cnx.execute("PRAGMA foreign_keys = ON")
            self._cnx.execute("PRAGMA journal_mode = WAL")
        return self._cnx

    def cerrar(self) -> None:
        if self._cnx is not None:
            self._cnx.commit()
            self._cnx.close()
            self._cnx = None

    def crear_esquema(self) -> None:
        esquema.crear(self)
        esquema.migrar_columnas_nuevas(self)
        esquema.sembrar_catalogos_base(self)

    def verificar_integridad(self) -> bool:
        """Verifica la integridad de la base SQLite con PRAGMA integrity_check."""
        try:
            res = self.escalar("PRAGMA integrity_check", (), "")
            return str(res).strip().lower() == "ok"
        except Exception:  # noqa: BLE001
            return False

    def ejecutar(self, sql: str, params: Iterable = ()) -> sqlite3.Cursor:
        cur = self.cnx.execute(sql, tuple(params))
        self.cnx.commit()
        return cur

    def uno(self, sql: str, params: Iterable = ()):
        cur = self.cnx.execute(sql, tuple(params))
        fila = cur.fetchone()
        return dict(fila) if fila else None

    def todos(self, sql: str, params: Iterable = ()) -> list:
        cur = self.cnx.execute(sql, tuple(params))
        return [dict(f) for f in cur.fetchall()]

    def escalar(self, sql: str, params: Iterable = (), defecto=0):
        cur = self.cnx.execute(sql, tuple(params))
        fila = cur.fetchone()
        if not fila:
            return defecto
        valor = fila[0]
        return defecto if valor is None else valor

    # -------------------------------------------------------- utilidades
    def siguiente_consecutivo(self, nombre: str) -> int:
        """Devuelve el siguiente numero de una serie y lo deja reservado."""
        self.cnx.execute(
            "INSERT INTO consecutivos(nombre, valor) VALUES(?, 1) "
            "ON CONFLICT(nombre) DO UPDATE SET valor = valor + 1",
            (nombre,),
        )
        self.cnx.commit()
        return int(self.escalar("SELECT valor FROM consecutivos WHERE nombre=?", (nombre,), 1))

    def respaldar(self, destino: Optional[str] = None) -> str:
        """Copia de seguridad consistente de la base de datos."""
        marca = datetime.now().strftime("%Y%m%d_%H%M%S")
        destino = destino or os.path.join(CONFIG.ruta_respaldos, f"respaldo_{marca}.db")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        self.cnx.commit()
        destino_cnx = sqlite3.connect(destino)
        with destino_cnx:
            self.cnx.backup(destino_cnx)
        destino_cnx.close()
        return destino

    def restaurar(self, origen: str) -> None:
        if not os.path.exists(origen):
            raise FileNotFoundError(origen)
        self.cerrar()
        shutil.copy2(origen, self.ruta)
        self.cnx  # reconecta


BD = BaseDatos()
