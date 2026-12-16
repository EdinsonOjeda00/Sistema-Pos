@echo off
chcp 65001 >nul
title Servicio Independiente de Facturacion Electronica DIAN Colombia
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    where python >nul 2>nul
    if errorlevel 1 (
        echo No se encontro Python 3.14+ en este equipo.
        pause
        exit /b 1
    )
    python -m dian_colombia --host 127.0.0.1 --port 8787 --datos "%~dp0datos_dian"
) else (
    py -m dian_colombia --host 127.0.0.1 --port 8787 --datos "%~dp0datos_dian"
)
if errorlevel 1 pause
