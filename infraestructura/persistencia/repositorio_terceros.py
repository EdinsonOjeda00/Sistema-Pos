# -*- coding: utf-8 -*-
"""Repositorio de clientes y proveedores sobre SQLite."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from dominio.dinero import Dinero
from dominio.terceros import Cliente, Proveedor


def marca() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class RepositorioTercerosSqlite:
    """Lee y escribe clientes y proveedores."""

    def __init__(self, conexion):
        self.conexion = conexion

    def guardar_cliente(self, cliente: Cliente) -> Cliente:
        cliente.validar()
        columnas = {"identificacion": cliente.identificacion, "nombre": cliente.nombre,
                    "telefono": cliente.telefono, "direccion": cliente.direccion,
                    "correo": cliente.correo, "ciudad": cliente.ciudad,
                    "tipo": cliente.tipo, "cupo_credito": cliente.cupo_credito.valor,
                    "notas": cliente.notas}
        if cliente.id:
            asignaciones = ", ".join(c + "=?" for c in columnas)
            self.conexion.ejecutar(
                "UPDATE clientes SET " + asignaciones + " WHERE id=?",
                list(columnas.values()) + [cliente.id])
            return cliente
        columnas["creado"] = marca()
        nombres = ", ".join(columnas)
        marcas = ", ".join("?" for _ in columnas)
        cursor = self.conexion.ejecutar(
            "INSERT INTO clientes(" + nombres + ") VALUES(" + marcas + ")",
            list(columnas.values()))
        cliente.id = cursor.lastrowid
        return cliente

    def obtener_cliente(self, cliente_id: int) -> Optional[Cliente]:
        fila = self.conexion.consultar_uno("SELECT * FROM clientes WHERE id=?",
                                           (cliente_id,))
        return self._cliente(fila) if fila else None

    def listar_clientes(self, filtro: str = "") -> list:
        sql = "SELECT * FROM clientes WHERE 1=1"
        params: list = []
        if filtro:
            sql += (" AND (nombre LIKE ? OR identificacion LIKE ? OR telefono LIKE ?"
                    " OR correo LIKE ?)")
            params += ["%" + filtro + "%"] * 4
        sql += " ORDER BY nombre COLLATE NOCASE"
        return [self._cliente(f) for f in self.conexion.consultar(sql, params)]

    def eliminar_cliente(self, cliente_id: int) -> None:
        facturas = self.conexion.escalar(
            "SELECT COUNT(*) FROM facturas WHERE cliente_id=?", (cliente_id,), 0)
        if facturas:
            raise ValueError("No se puede eliminar: el cliente tiene facturas.")
        self.conexion.ejecutar("DELETE FROM clientes WHERE id=?", (cliente_id,))

    @staticmethod
    def _cliente(fila: dict) -> Cliente:
        return Cliente(
            id=fila["id"], nombre=fila["nombre"],
            identificacion=fila.get("identificacion") or "",
            telefono=fila.get("telefono") or "",
            direccion=fila.get("direccion") or "",
            correo=fila.get("correo") or "",
            ciudad=fila.get("ciudad") or "",
            tipo=fila.get("tipo") or "Cliente",
            cupo_credito=Dinero.desde(fila.get("cupo_credito") or 0),
            notas=fila.get("notas") or "")

    def guardar_proveedor(self, proveedor: Proveedor) -> Proveedor:
        proveedor.validar()
        columnas = {"identificacion": proveedor.identificacion, "nombre": proveedor.nombre,
                    "contacto": proveedor.contacto, "telefono": proveedor.telefono,
                    "direccion": proveedor.direccion, "correo": proveedor.correo,
                    "ciudad": proveedor.ciudad, "notas": proveedor.notas}
        if proveedor.id:
            asignaciones = ", ".join(c + "=?" for c in columnas)
            self.conexion.ejecutar(
                "UPDATE proveedores SET " + asignaciones + " WHERE id=?",
                list(columnas.values()) + [proveedor.id])
            return proveedor
        columnas["creado"] = marca()
        nombres = ", ".join(columnas)
        marcas = ", ".join("?" for _ in columnas)
        cursor = self.conexion.ejecutar(
            "INSERT INTO proveedores(" + nombres + ") VALUES(" + marcas + ")",
            list(columnas.values()))
        proveedor.id = cursor.lastrowid
        return proveedor

    def obtener_proveedor(self, proveedor_id: int) -> Optional[Proveedor]:
        fila = self.conexion.consultar_uno("SELECT * FROM proveedores WHERE id=?",
                                           (proveedor_id,))
        return self._proveedor(fila) if fila else None

    def listar_proveedores(self, filtro: str = "") -> list:
        sql = "SELECT * FROM proveedores WHERE 1=1"
        params: list = []
        if filtro:
            sql += (" AND (nombre LIKE ? OR identificacion LIKE ? OR contacto LIKE ?"
                    " OR correo LIKE ?)")
            params += ["%" + filtro + "%"] * 4
        sql += " ORDER BY nombre COLLATE NOCASE"
        return [self._proveedor(f) for f in self.conexion.consultar(sql, params)]

    def eliminar_proveedor(self, proveedor_id: int) -> None:
        compras = self.conexion.escalar(
            "SELECT COUNT(*) FROM compras WHERE proveedor_id=?", (proveedor_id,), 0)
        if compras:
            raise ValueError("No se puede eliminar: el proveedor tiene compras.")
        self.conexion.ejecutar("UPDATE productos SET proveedor_id=NULL "
                               "WHERE proveedor_id=?", (proveedor_id,))
        self.conexion.ejecutar("DELETE FROM proveedores WHERE id=?", (proveedor_id,))

    @staticmethod
    def _proveedor(fila: dict) -> Proveedor:
        return Proveedor(
            id=fila["id"], nombre=fila["nombre"],
            identificacion=fila.get("identificacion") or "",
            contacto=fila.get("contacto") or "",
            telefono=fila.get("telefono") or "",
            direccion=fila.get("direccion") or "",
            correo=fila.get("correo") or "",
            ciudad=fila.get("ciudad") or "",
            notas=fila.get("notas") or "")
