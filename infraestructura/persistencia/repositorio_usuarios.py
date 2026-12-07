# -*- coding: utf-8 -*-
"""Repositorio de usuarios, con el cifrado de contrasenas."""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Optional

USUARIO_INICIAL = "admin"
CLAVE_INICIAL = "admin123"
NOMBRE_INICIAL = "Administrador del sistema"


def cifrar_clave(clave: str) -> str:
    """Hash de la contrasena. Nunca se guarda en claro."""
    return hashlib.sha256(("sif_" + clave).encode("utf-8")).hexdigest()


class RepositorioUsuariosSqlite:
    """Lee y escribe usuarios del sistema."""

    def __init__(self, conexion):
        self.conexion = conexion

    def hay_usuarios(self) -> bool:
        return int(self.conexion.escalar("SELECT COUNT(*) FROM usuarios", (), 0)) > 0

    def crear_administrador_inicial(self) -> Optional[int]:
        """Crea el administrador solo si la tabla esta vacia."""
        if self.hay_usuarios():
            return None
        return self.guardar({"usuario": USUARIO_INICIAL, "clave": CLAVE_INICIAL,
                             "nombre": NOMBRE_INICIAL, "perfil": "administrador",
                             "activo": True})

    def autenticar(self, usuario: str, clave: str) -> Optional[dict]:
        fila = self.conexion.consultar_uno(
            "SELECT * FROM usuarios WHERE usuario=? AND activo=1", (usuario,))
        if not fila or fila["clave_hash"] != cifrar_clave(clave):
            return None
        return fila

    def listar(self) -> list:
        return self.conexion.consultar("SELECT * FROM usuarios ORDER BY nombre")

    def guardar(self, datos: dict, usuario_id: Optional[int] = None) -> int:
        if usuario_id:
            self.conexion.ejecutar(
                "UPDATE usuarios SET usuario=?, nombre=?, perfil=?, activo=? WHERE id=?",
                (datos["usuario"], datos["nombre"], datos.get("perfil", "vendedor"),
                 1 if datos.get("activo", True) else 0, usuario_id))
            if datos.get("clave"):
                self.conexion.ejecutar("UPDATE usuarios SET clave_hash=? WHERE id=?",
                                       (cifrar_clave(datos["clave"]), usuario_id))
            return usuario_id
        cursor = self.conexion.ejecutar(
            "INSERT INTO usuarios(usuario, clave_hash, nombre, perfil, activo, creado) "
            "VALUES(?,?,?,?,?,?)",
            (datos["usuario"], cifrar_clave(datos["clave"]), datos["nombre"],
             datos.get("perfil", "vendedor"), 1 if datos.get("activo", True) else 0,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        return cursor.lastrowid

    def cambiar_clave(self, usuario_id: int, clave_nueva: str) -> None:
        self.conexion.ejecutar("UPDATE usuarios SET clave_hash=? WHERE id=?",
                               (cifrar_clave(clave_nueva), usuario_id))

    def eliminar(self, usuario_id: int) -> None:
        administradores = self.conexion.escalar(
            "SELECT COUNT(*) FROM usuarios WHERE perfil='administrador' AND activo=1",
            (), 0)
        fila = self.conexion.consultar_uno("SELECT * FROM usuarios WHERE id=?",
                                           (usuario_id,))
        if fila and fila["perfil"] == "administrador" and administradores <= 1:
            raise ValueError("Debe existir al menos un administrador activo.")
        self.conexion.ejecutar("DELETE FROM usuarios WHERE id=?", (usuario_id,))
