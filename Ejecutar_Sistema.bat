@echo off
chcp 65001 >nul
title Sistema Integral de Facturacion, Ventas e Inventario
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo  No se encontro Python en este equipo.
    echo  Instale Python 3.9 o superior desde https://www.python.org/downloads/
    echo  y marque la casilla "Add Python to PATH" durante la instalacion.
    echo.
    pause
    exit /b 1
)

python -c "import PySide6" >nul 2>nul
if errorlevel 1 (
    echo.
    echo  Instalando las librerias necesarias por primera vez...
    echo.
    python -m pip install -r requisitos.txt
    if errorlevel 1 (
        echo.
        echo  No se pudieron instalar las librerias. Revise su conexion a internet.
        pause
        exit /b 1
    )
)

python main.py
if errorlevel 1 pause
