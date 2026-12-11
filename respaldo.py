# -*- coding: utf-8 -*-
"""Copias de seguridad, verificacion de integridad, restauracion y exportacion completa."""
from __future__ import annotations

import os
import shutil
import sqlite3
import zipfile
from datetime import datetime

from config import CONFIG
from database import BD


def verificar_integridad_archivo(ruta_bd: str) -> bool:
    """Ejecuta PRAGMA integrity_check sobre un archivo SQLite de respaldo."""
    if not os.path.exists(ruta_bd):
        return False
    cnx = None
    try:
        cnx = sqlite3.connect(ruta_bd)
        res = cnx.execute("PRAGMA integrity_check").fetchone()
        return bool(res and str(res[0]).strip().lower() == "ok")
    except Exception:  # noqa: BLE001
        return False
    finally:
        if cnx is not None:
            cnx.close()


def crear_respaldo(tipo: str = "Manual", usuario: str = "",
                   carpeta_externa: str = "") -> dict:
    """Copia de seguridad consistente con verificacion de integridad y registro."""
    ruta = BD.respaldar()
    integridad = verificar_integridad_archivo(ruta)
    tamano = os.path.getsize(ruta) if os.path.exists(ruta) else 0
    externa = carpeta_externa or CONFIG.get("respaldo_carpeta_externa", "")
    ruta_externa = ""
    if externa and os.path.isdir(externa):
        try:
            destino_ext = os.path.join(externa, os.path.basename(ruta))
            shutil.copy2(ruta, destino_ext)
            ruta_externa = destino_ext
        except OSError:
            ruta_externa = ""

    fecha_txt = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        BD.ejecutar(
            "INSERT INTO backups(fecha, archivo, ruta, tamano_bytes, integridad_ok, "
            "tipo, ubicacion_externa, usuario) VALUES(?,?,?,?,?,?,?,?)",
            (fecha_txt, os.path.basename(ruta), ruta, tamano,
             1 if integridad else 0, tipo, ruta_externa, usuario or "sistema"),
        )
    except Exception:  # noqa: BLE001
        pass

    return {
        "ruta": ruta,
        "archivo": os.path.basename(ruta),
        "tamano": tamano,
        "integridad_ok": integridad,
        "ubicacion_externa": ruta_externa,
        "fecha": datetime.now().strftime("%d/%m/%Y %H:%M"),
    }


def respaldo_automatico(usuario: str = "sistema") -> dict | None:
    """Crea un respaldo automatico al cerrar si esta habilitado en configuracion."""
    if not CONFIG.booleano("respaldo_automatico", True):
        return None
    try:
        return crear_respaldo(tipo="Automatico", usuario=usuario)
    except Exception:  # noqa: BLE001
        return None


def listar_respaldos() -> list:
    carpeta = CONFIG.ruta_respaldos
    archivos = []
    registros = {}
    try:
        for fila in BD.todos("SELECT * FROM backups ORDER BY id DESC"):
            registros[fila["archivo"]] = fila
    except Exception:  # noqa: BLE001
        pass

    for nombre in sorted(os.listdir(carpeta), reverse=True):
        if not nombre.endswith(".db"):
            continue
        ruta = os.path.join(carpeta, nombre)
        reg = registros.get(nombre, {})
        archivos.append({
            "ruta": ruta,
            "archivo": nombre,
            "tamano": os.path.getsize(ruta),
            "tipo": reg.get("tipo", "Manual"),
            "integridad_ok": bool(reg.get("integridad_ok", 1)),
            "ubicacion_externa": reg.get("ubicacion_externa", ""),
            "fecha": datetime.fromtimestamp(os.path.getmtime(ruta)).strftime("%d/%m/%Y %H:%M"),
        })
    return archivos


def restaurar_respaldo(ruta: str) -> None:
    if not os.path.exists(ruta):
        raise FileNotFoundError(ruta)
    if not verificar_integridad_archivo(ruta):
        raise ValueError("El archivo de respaldo esta danado o no paso la verificacion de integridad.")
    crear_respaldo(tipo="Pre-restauracion", usuario="sistema")
    BD.restaurar(ruta)


def exportar_todo(destino: str) -> str:
    """Exporta toda la informacion a un archivo ZIP con CSV por tabla."""
    import csv
    temporal = destino + ".tmp"
    os.makedirs(os.path.dirname(os.path.abspath(destino)) or ".", exist_ok=True)
    tablas = [
        "productos", "taxes", "price_lists", "product_prices",
        "clientes", "proveedores", "quotes", "quote_items",
        "facturas", "factura_detalle", "payments", "sales_returns", "sales_return_items",
        "compras", "compra_detalle", "movimientos",
        "cash_sessions", "cash_movements", "gastos",
        "accounts_receivable", "receivable_payments",
        "accounts_payable", "payable_payments",
        "electronic_documents", "document_events",
        "usuarios", "role_permissions", "historial", "backups",
    ]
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
