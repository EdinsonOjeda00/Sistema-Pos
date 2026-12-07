# -*- coding: utf-8 -*-
"""Utilidades del sistema operativo usadas por la interfaz."""
from __future__ import annotations

import os
import platform
import subprocess
import sys


def abrir_documento(ruta: str) -> bool:
    """Abre un archivo (PDF, Excel) con la aplicacion predeterminada del sistema."""
    if not os.path.exists(ruta):
        return False
    try:
        if os.name == "nt":
            os.startfile(ruta)  # noqa: S606
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", ruta], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return True
        subprocess.Popen(["xdg-open", ruta], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True
    except Exception:  # noqa: BLE001
        return False


def abrir_carpeta(ruta: str) -> bool:
    return abrir_documento(ruta)


def impresoras_instaladas() -> list:
    """Lista las impresoras instaladas en el computador."""
    if os.name == "nt":
        try:
            salida = subprocess.run(
                ["wmic", "printer", "get", "name"], capture_output=True, text=True,
                timeout=8, check=False)
            nombres = [linea.strip() for linea in salida.stdout.splitlines()[1:]
                       if linea.strip()]
            return nombres
        except Exception:  # noqa: BLE001
            return []
    try:
        salida = subprocess.run(["lpstat", "-p"], capture_output=True, text=True,
                                timeout=8, check=False)
        nombres = []
        for linea in salida.stdout.splitlines():
            if linea.startswith("printer"):
                partes = linea.split()
                if len(partes) > 1:
                    nombres.append(partes[1])
        return nombres
    except Exception:  # noqa: BLE001
        return []


def informacion_equipo() -> dict:
    return {"sistema": f"{platform.system()} {platform.release()}",
            "equipo": platform.node(),
            "python": platform.python_version()}
