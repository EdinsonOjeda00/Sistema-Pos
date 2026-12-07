# -*- coding: utf-8 -*-
"""Repositorio de facturas sobre SQLite, con su detalle."""
from __future__ import annotations

from typing import Optional

from dominio.facturas import Factura
from infraestructura.persistencia.mapeadores import (factura_a_columnas,
                                                     factura_desde_fila,
                                                     linea_a_columnas)


class RepositorioFacturasSqlite:
    """Lee y escribe facturas y su detalle."""

    def __init__(self, conexion):
        self.conexion = conexion

    def guardar(self, factura: Factura) -> Factura:
        if self.obtener_por_numero(factura.numero) is not None:
            raise ValueError("La factura " + str(factura.numero) + " ya existe.")
        columnas = factura_a_columnas(factura)
        nombres = ", ".join(columnas)
        marcas = ", ".join("?" for _ in columnas)
        cursor = self.conexion.ejecutar(
            "INSERT INTO facturas(" + nombres + ") VALUES(" + marcas + ")",
            list(columnas.values()))
        factura.id = cursor.lastrowid
        for linea in factura.lineas:
            datos = linea_a_columnas(factura.id, linea)
            nombres_linea = ", ".join(datos)
            marcas_linea = ", ".join("?" for _ in datos)
            self.conexion.ejecutar(
                "INSERT INTO factura_detalle(" + nombres_linea + ") VALUES("
                + marcas_linea + ")", list(datos.values()))
        return factura

    def marcar_anulada(self, factura_id: int, motivo: str) -> None:
        fila = self.conexion.consultar_uno(
            "SELECT observaciones FROM facturas WHERE id=?", (factura_id,))
        previas = (fila or {}).get("observaciones") or ""
        self.conexion.ejecutar(
            "UPDATE facturas SET anulada=1, estado='Anulada', observaciones=? "
            "WHERE id=?", ((previas + " | ANULADA: " + str(motivo)).strip(), factura_id))

    def obtener(self, factura_id: int) -> Optional[Factura]:
        fila = self.conexion.consultar_uno("SELECT * FROM facturas WHERE id=?",
                                           (factura_id,))
        if not fila:
            return None
        return factura_desde_fila(fila, self._detalle(factura_id))

    def obtener_por_numero(self, numero: str) -> Optional[Factura]:
        fila = self.conexion.consultar_uno("SELECT * FROM facturas WHERE numero=?",
                                           (numero,))
        if not fila:
            return None
        return factura_desde_fila(fila, self._detalle(fila["id"]))

    def listar(self, desde: str = "", hasta: str = "", filtro: str = "",
               limite: int = 500) -> list:
        sql = "SELECT * FROM facturas WHERE 1=1"
        params: list = []
        if desde:
            sql += " AND date(fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(fecha) <= date(?)"
            params.append(hasta)
        if filtro:
            sql += (" AND (numero LIKE ? OR cliente_nombre LIKE ? OR cliente_doc LIKE ?"
                    " OR usuario LIKE ?)")
            params += ["%" + filtro + "%"] * 4
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return [factura_desde_fila(f, self._detalle(f["id"]))
                for f in self.conexion.consultar(sql, params)]

    def _detalle(self, factura_id: int) -> list:
        return self.conexion.consultar(
            "SELECT * FROM factura_detalle WHERE factura_id=? ORDER BY id",
            (factura_id,))
