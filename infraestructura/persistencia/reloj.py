# -*- coding: utf-8 -*-
"""Reloj del sistema. Se inyecta para poder probar con fechas fijas."""
from __future__ import annotations

from datetime import datetime


class RelojSistema:
    """Implementa el puerto Reloj usando la hora del equipo."""

    def ahora(self) -> datetime:
        return datetime.now()

    def hoy(self) -> str:
        return datetime.now().strftime("%Y-%m-%d")


class RelojFijo:
    """Reloj de prueba: devuelve siempre el mismo momento."""

    def __init__(self, momento: datetime):
        self.momento = momento

    def ahora(self) -> datetime:
        return self.momento

    def hoy(self) -> str:
        return self.momento.strftime("%Y-%m-%d")
