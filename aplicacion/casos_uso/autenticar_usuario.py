# -*- coding: utf-8 -*-
"""Caso de uso: autenticar a un usuario y conocer sus permisos."""
from __future__ import annotations

from dataclasses import dataclass

from dominio.errores import ErrorAcceso
from dominio.permisos import ETIQUETA_PERFIL, Perfil, PermisosDePerfil


@dataclass
class ComandoAutenticar:
    usuario: str
    clave: str


class AutenticarUsuario:
    """Valida las credenciales y devuelve la sesion con sus permisos."""

    def __init__(self, usuarios, bitacora=None):
        self.usuarios = usuarios
        self.bitacora = bitacora

    def ejecutar(self, comando: ComandoAutenticar) -> dict:
        if not comando.usuario or not comando.clave:
            raise ErrorAcceso("Ingrese el usuario y la contrasena.")
        fila = self.usuarios.autenticar(comando.usuario.strip(), comando.clave)
        if fila is None:
            self._anotar(comando.usuario, "Acceso fallido", "Clave incorrecta")
            raise ErrorAcceso("Usuario o contrasena incorrectos.")
        perfil = Perfil(fila["perfil"])
        self._anotar(comando.usuario, "Inicio de sesion",
                     "Perfil " + ETIQUETA_PERFIL[perfil])
        return {"usuario": fila["usuario"], "nombre": fila["nombre"],
                "perfil": perfil, "permisos": PermisosDePerfil.para(perfil)}

    def _anotar(self, usuario, accion, detalle) -> None:
        if self.bitacora is not None:
            self.bitacora.registrar(usuario, accion, "SEGURIDAD", detalle)
