# -*- coding: utf-8 -*-
"""Copias de seguridad, restauracion y exportacion completa de la informacion."""
from __future__ import annotations

import json
import os
import shutil
import zipfile
from datetime import datetime

from config import CONFIG
from database import BD


def crear_respaldo():
    """Copia de seguridad de la base de datos. Devuelve (ruta, tamano)."""
    ruta = BD.respaldar()
    return {"ruta": ruta, "archivo": os.path.basename(ruta),
            "tamano": os.path.getsize(ruta), "fecha": datetime.now().strftime("%d/%m/%Y %H:%M")}


def listar_respaldos() -> list:
    carpeta = CONFIG.ruta_respaldos
    archivos = []
    for nombre in sorted(os.listdir(carpeta), reverse=True):
        if not nombre.endswith(".db"):
            continue
        ruta = os.path.join(carpeta, nombre)
        archivos.append({"ruta": ruta, "archivo": nombre,
                         "tamano": os.path.getsize(ruta),
                         "fecha": datetime.fromtimestamp(os.path.getmtime(ruta))
                         .strftime("%d/%m/%Y %H:%M")})
    return archivos


def restaurar_respaldo(ruta: str) -> None:
    if not os.path.exists(ruta):
        raise FileNotFoundError(ruta)
    BD.respaldar()  # respaldo de seguridad antes de sobrescribir
    BD.restaurar(ruta)


def exportar_todo(destino: str) -> str:
    """Exporta toda la informacion a un archivo ZIP con CSV por tabla."""
    import csv
    temporal = destino + ".tmp"
    os.makedirs(os.path.dirname(os.path.abspath(destino)) or ".", exist_ok=True)
    tablas = ["productos", "clientes", "proveedores", "facturas", "factura_detalle",
              "compras", "compra_detalle", "movimientos", "usuarios", "historial",
              "gastos"]
    with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED) as zipf:
        for tabla in tablas:
            try:
                filas = BD.todos(f"SELECT * FROM {tabla}")
            except Exception:  # noqa: BLE001
                continue
            nombre_csv = os.path.join(CONFIG.ruta_respaldos, f"{tabla}.csv")
            with open(nombre_csv, "w", newline="", encoding="utf-8-sig") as fh:
                if filas:
                    escritor = csv.DictWriter(fh, fieldnames=list(filas[0].keys()), delimiter=";")
                    escritor.writeheader()
                    escritor.writerows(filas)
            zipf.write(nombre_csv, f"datos/{tabla}.csv")
            os.remove(nombre_csv)
        zipf.write(BD.ruta, "datos/sistema.db")
        if os.path.exists(CONFIG.ruta):
            zipf.write(CONFIG.ruta, "datos/configuracion.json")
    os.replace(temporal, destino)
    return destino
