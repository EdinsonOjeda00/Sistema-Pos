# -*- coding: utf-8 -*-
"""Bitacora de operaciones, guardada en la tabla historial."""
from __future__ import annotations

import platform
from datetime import datetime


class BitacoraSqlite:
    """Implementa el puerto Bitacora."""

    def __init__(self, conexion):
        self.conexion = conexion

    def registrar(self, usuario: str, accion: str, modulo: str,
                  detalle: str = "") -> None:
        self.conexion.ejecutar(
            "INSERT INTO historial(fecha, usuario, accion, modulo, detalle, equipo) "
            "VALUES(?,?,?,?,?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), usuario or "sistema",
             accion, modulo, detalle, platform.node() or "local"))

    def listar(self, limite: int = 500, filtro: str = "") -> list:
        sql = "SELECT * FROM historial WHERE 1=1"
        params: list = []
        if filtro:
            sql += (" AND (accion LIKE ? OR modulo LIKE ? OR usuario LIKE ?"
                    " OR detalle LIKE ?)")
            params += ["%" + filtro + "%"] * 4
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.conexion.consultar(sql, params)
