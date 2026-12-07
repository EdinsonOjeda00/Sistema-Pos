# -*- coding: utf-8 -*-
"""
Contenedor de dependencias.

Es el unico lugar donde se decide que implementacion concreta usa cada puerto,
y donde se arman los casos de uso. La interfaz recibe los objetos ya
construidos: no instancia repositorios ni conoce la base de datos.

No toca la interfaz existente: convive con ella mientras se migra panel a
panel, de modo que en ningun momento se queda sin algo que funcione.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from aplicacion.casos_uso.ajustar_stock import AjustarStock
from aplicacion.casos_uso.anular_factura import AnularFactura
from aplicacion.casos_uso.autenticar_usuario import AutenticarUsuario
from aplicacion.casos_uso.emitir_factura import EmitirFactura
from aplicacion.casos_uso.entrada_mercancia import EntradaMercancia
from aplicacion.casos_uso.registrar_compra import RegistrarCompra
from aplicacion.casos_uso.registrar_producto import RegistrarProducto
from aplicacion.servicios.consulta_inventario import ConsultaInventario
from aplicacion.servicios.consulta_ventas import ConsultaVentas
from aplicacion.servicios.servicio_reportes import ServicioReportes
from infraestructura.persistencia import esquema
from infraestructura.persistencia.bitacora import BitacoraSqlite
from infraestructura.persistencia.conexion import (ConexionSqlite,
                                                   UnidadDeTrabajoSqlite)
from infraestructura.persistencia.reloj import RelojSistema
from infraestructura.persistencia.repositorio_compras import RepositorioComprasSqlite
from infraestructura.persistencia.repositorio_consecutivos import \
    RepositorioConsecutivosSqlite
from infraestructura.persistencia.repositorio_facturas import RepositorioFacturasSqlite
from infraestructura.persistencia.repositorio_movimientos import \
    RepositorioMovimientosSqlite
from infraestructura.persistencia.repositorio_productos import RepositorioProductosSqlite
from infraestructura.persistencia.repositorio_terceros import RepositorioTercerosSqlite
from infraestructura.persistencia.repositorio_usuarios import RepositorioUsuariosSqlite


@dataclass
class Ajustes:
    """Datos de la empresa que usan los documentos."""

    nombre: str = ""
    nit: str = ""
    direccion: str = ""
    telefono: str = ""
    correo: str = ""
    ciudad: str = ""
    logo: str = ""
    moneda_simbolo: str = "$"
    moneda_codigo: str = "COP"
    moneda_decimales: int = 0
    impuesto_nombre: str = "IVA"
    impuesto_tarifa: float = 19.0

    def como_diccionario(self) -> dict:
        return dict(self.__dict__)


class Contenedor:
    """Arma y guarda las dependencias del sistema."""

    def __init__(self, carpeta_datos: str, ajustes: Ajustes = None,
                 crear_esquema: bool = True):
        self.carpeta_datos = carpeta_datos
        os.makedirs(carpeta_datos, exist_ok=True)
        self.ajustes = ajustes or Ajustes()

        self.conexion = ConexionSqlite(os.path.join(carpeta_datos, "sistema.db"))
        if crear_esquema:
            esquema.crear(self.conexion)
        self.unidad = UnidadDeTrabajoSqlite(self.conexion)
        self.reloj = RelojSistema()
        self.bitacora = BitacoraSqlite(self.conexion)

        self.productos = RepositorioProductosSqlite(self.conexion)
        self.movimientos = RepositorioMovimientosSqlite(self.conexion, self.productos)
        self.facturas = RepositorioFacturasSqlite(self.conexion)
        self.compras = RepositorioComprasSqlite(self.conexion)
        self.terceros = RepositorioTercerosSqlite(self.conexion)
        self.usuarios = RepositorioUsuariosSqlite(self.conexion)
        self.consecutivos = RepositorioConsecutivosSqlite(self.conexion)

        self.registrar_producto = RegistrarProducto(self.productos,
                                                    self.movimientos, self.bitacora)
        self.entrada_mercancia = EntradaMercancia(self.productos, self.movimientos,
                                                  self.unidad, self.bitacora)
        self.emitir_factura = EmitirFactura(self.productos, self.facturas,
                                            self.movimientos, self.consecutivos,
                                            self.unidad, self.bitacora)
        self.anular_factura = AnularFactura(self.facturas, self.movimientos,
                                            self.unidad, self.bitacora)
        self.registrar_compra = RegistrarCompra(self.productos, self.compras,
                                                self.movimientos, self.consecutivos,
                                                self.unidad, self.bitacora)
        self.ajustar_stock = AjustarStock(self.productos, self.movimientos,
                                          self.bitacora)
        self.autenticar = AutenticarUsuario(self.usuarios, self.bitacora)

        self.consulta_inventario = ConsultaInventario(self.productos, self.movimientos)
        self.consulta_ventas = ConsultaVentas(self.facturas)
        self.reportes = ServicioReportes(self.consulta_ventas,
                                         self.consulta_inventario)

    def cerrar(self) -> None:
        self.conexion.cerrar()
