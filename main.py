#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SISTEMA INTEGRAL DE FACTURACION, VENTAS Y CONTROL DE INVENTARIO
===============================================================
Aplicacion de escritorio (nativa) para pequenas empresas de comerciailizacion de
aire acondicionado, refrigeracion, repuestos, herramientas y ferreteria.

Como ejecutarla
---------------
    python main.py

Requisitos
----------
    Python 3.9 o superior  +  PySide6

    Instalacion de las dependencias (solo la primera vez):

        pip install -r requisitos.txt

Los datos se guardan en la carpeta "datos" junto a este archivo, en una base de
datos SQLite. No necesita internet ni servidor: todo funciona en el computador.
"""
from __future__ import annotations

import os
import sys

RUTA = os.path.dirname(os.path.abspath(__file__))
if RUTA not in sys.path:
    sys.path.insert(0, RUTA)


def verificar_dependencias() -> bool:
    """Comprueba que el entorno tenga lo necesario antes de abrir la ventana."""
    try:
        import PySide6  # noqa: F401
    except ImportError:
        mensaje = (
            "Falta la libreria PySide6, necesaria para la interfaz de escritorio.\n\n"
            "Abra una terminal en esta carpeta y ejecute:\n\n"
            "    pip install -r requisitos.txt\n\n"
            "o directamente:\n\n"
            "    pip install PySide6")
        print(mensaje)
        try:
            import tkinter
            from tkinter import messagebox
            raiz = tkinter.Tk()
            raiz.withdraw()
            messagebox.showerror("Sistema Integral de Facturacion", mensaje)
            raiz.destroy()
        except Exception:  # noqa: BLE001
            pass
        return False
    return True


def preparar_datos() -> None:
    """Crea la base de datos, el esquema, el administrador y el catalogo inicial."""
    from database import BD
    from servicios import Seguridad

    BD.crear_esquema()
    Seguridad().crear_admin_inicial()
    marcar_catalogo_demo()


def marcar_catalogo_demo() -> int:
    """
    Deja marcados los productos del catalogo de ejemplo.

    Actualiza bases creadas con una version anterior (agrega la columna si
    falta) y marca los codigos de demostracion, para que el boton "Vaciar
    catalogo de ejemplo" sepa que puede borrar sin tocar productos reales.
    Nunca marca un producto cuyo codigo no este en la lista.
    """
    from infraestructura.persistencia import esquema
    from database import BD

    esquema.migrar_columnas_nuevas(BD)
    total = esquema.marcar_catalogo_demo(BD)
    if total:
        print(f"Catalogo de ejemplo marcado: {total} productos.")
    return total


def main() -> int:
    if not verificar_dependencias():
        return 1

    preparar_datos()

    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QDialog
        from interfaz import estilo
        from interfaz.login import DialogoLogin
        from interfaz.ventana import VentanaPrincipal
        from servicios import Seguridad
    except ModuleNotFoundError as fallo:
        faltante = getattr(fallo, "name", "") or str(fallo)
        print("\n" + "=" * 68)
        print("  FALTA UN ARCHIVO O UNA LIBRERIA DEL SISTEMA")
        print("=" * 68)
        print(f"\n  Detalle: {fallo}\n")
        if faltante.startswith("interfaz"):
            print("  Falta un archivo de la carpeta 'interfaz'. Verifique que existan")
            print("  todos los archivos dentro de la subcarpeta 'interfaz', en especial")
            print("  los que el mensaje de error nombra, y vuelva a intentarlo.")
        else:
            print("  Falta una libreria. Instalela con:")
            print("      pip install -r requisitos.txt")
        print("=" * 68 + "\n")
        try:
            input("Presione una tecla para cerrar...")
        except EOFError:
            pass
        return 1

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True) \
        if hasattr(QApplication, "setAttribute") else None
    app = QApplication(sys.argv)
    app.setApplicationName("Sistema Integral de Facturacion, Ventas e Inventario")
    app.setOrganizationName("Sistema Integral")
    estilo.aplicar(app)

    seguridad = Seguridad()
    while True:
        acceso = DialogoLogin(seguridad)
        if acceso.exec() != QDialog.Accepted or not acceso.usuario:
            return 0
        ventana = VentanaPrincipal(acceso.usuario)
        ventana.show()
        app.exec()
        if not getattr(ventana, "reiniciar", False):
            return 0


if __name__ == "__main__":
    sys.exit(main())
