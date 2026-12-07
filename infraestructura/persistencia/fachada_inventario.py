# -*- coding: utf-8 -*-
"""
Fachada de inventario para la interfaz.

Junta las dos mitades que la pantalla necesita sin que esta las conozca:
la lectura sale del servicio de consulta y la escritura entra por los casos
de uso. Asi el panel deja de llamar a la capa de servicios antigua y no
instancia repositorios ni arma SQL.

Los nombres de los metodos son los que ya usa la pantalla, de modo que migrar
un panel es cambiar de donde viene el objeto, no reescribir cada llamada.
"""
from __future__ import annotations

from aplicacion.casos_uso.ajustar_stock import ComandoAjustarStock
from aplicacion.casos_uso.entrada_mercancia import ComandoEntrada, LineaEntrada
from aplicacion.casos_uso.registrar_producto import ComandoRegistrarProducto


class FachadaInventario:
    """Lectura por el servicio de consulta y escritura por los casos de uso."""

    def __init__(self, consulta, contenedor=None, usuario: str = ""):
        self.consulta = consulta
        self.contenedor = contenedor
        self.usuario = usuario

    # ------------------------------------------------------------- lectura
    def listar(self, filtro: str = "", categoria: str = "", solo_activos: bool = True,
               orden: str = "nombre") -> list:
        """Productos en filas planas, ya ordenados segun el criterio pedido."""
        productos = self.consulta.listar(filtro, categoria)
        claves = {
            "nombre": lambda p: (p.get("nombre") or "").lower(),
            "barras": lambda p: p.get("codigo_barras") or "",
            "marca": lambda p: (p.get("marca") or "").lower(),
            "categoria": lambda p: (p.get("categoria") or "").lower(),
            "stock": lambda p: float(p.get("stock") or 0),
            "precio": lambda p: float(p.get("precio_venta") or 0),
        }
        return sorted(productos, key=claves.get(orden, claves["nombre"]))

    def buscar_por_codigo(self, codigo: str):
        """Producto por codigo, como fila plana, o None."""
        producto = self.contenedor.productos.buscar_por_codigo(codigo)
        return self._a_dict(producto) if producto else None

    def obtener(self, producto_id: int):
        producto = self.contenedor.productos.obtener(producto_id)
        return self._a_dict(producto) if producto else None

    def categorias(self) -> list:
        return self.consulta.categorias()

    def stock_bajo(self) -> list:
        return [dict(p) for p in self.consulta.stock_bajo()]

    def agotados(self) -> list:
        return [dict(p) for p in self.consulta.agotados()]

    def valor_inventario(self, criterio: str = "costo") -> float:
        return self.consulta.valor_inventario(criterio)

    def movimientos(self, producto_id: int = None, limite: int = 300,
                    tipo: str = "", desde: str = "", hasta: str = "") -> list:
        return [dict(m) for m in self.consulta.movimientos(
            producto_id=producto_id, limite=limite, tipo=tipo,
            desde=desde, hasta=hasta)]

    def historial_producto(self, producto_id: int) -> list:
        return self.movimientos(producto_id=producto_id, limite=1000)

    def total_productos(self) -> int:
        return self.consulta.total_productos()

    def total_unidades(self) -> float:
        return self.consulta.total_unidades()

    # ------------------------------------------------------------ escritura
    def guardar_producto(self, datos: dict, producto_id: int = None) -> int:
        """Alta o edicion por el caso de uso RegistrarProducto."""
        comando = ComandoRegistrarProducto(
            codigo_barras=datos.get("codigo_barras", ""),
            nombre=datos.get("nombre", ""),
            descripcion=datos.get("descripcion", ""),
            categoria=datos.get("categoria", "General"),
            marca=datos.get("marca", ""),
            referencia=datos.get("referencia", ""),
            unidad=datos.get("unidad", "Unidad"),
            costo=float(datos.get("costo") or 0),
            precio_venta=float(datos.get("precio_venta") or 0),
            impuesto_tarifa=float(datos.get("impuesto_tarifa") or 0),
            stock_inicial=float(datos.get("stock") or 0),
            stock_minimo=float(datos.get("stock_minimo") or 0),
            ubicacion=datos.get("ubicacion", ""),
            proveedor_id=datos.get("proveedor_id"),
            producto_id=producto_id)
        producto = self.contenedor.registrar_producto.ejecutar(
            comando, datos.get("usuario") or self.usuario)
        return producto.id

    def entrada_mercancia(self, lineas: list, usuario: str = "",
                          referencia: str = "", origen: str = "ENTRADA",
                          observacion: str = "") -> list:
        """Ingreso de mercancia por el caso de uso EntradaMercancia."""
        comando = ComandoEntrada(
            lineas=[LineaEntrada(
                producto_id=int(l["producto_id"]),
                cantidad=float(l["cantidad"]),
                costo_unitario=float(l.get("costo_unitario") or 0),
                observacion=l.get("observacion", "")) for l in lineas],
            referencia=referencia, origen=origen, observacion=observacion)
        return self.contenedor.entrada_mercancia.ejecutar(
            comando, usuario or self.usuario)

    def ajustar_inventario(self, producto_id: int, cantidad_contada: float,
                           usuario: str = "", motivo: str = "") -> float:
        """Ajuste por toma fisica, por el caso de uso AjustarStock."""
        comando = ComandoAjustarStock(producto_id=producto_id,
                                      cantidad_contada=cantidad_contada,
                                      motivo=motivo)
        return self.contenedor.ajustar_stock.ejecutar(
            comando, usuario or self.usuario)

    # --------------------------------------------------------------- apoyo
    @staticmethod
    def _a_dict(producto) -> dict:
        return {
            "id": producto.id,
            "codigo_barras": producto.codigo_barras,
            "nombre": producto.nombre,
            "descripcion": producto.descripcion,
            "categoria": producto.categoria,
            "marca": producto.marca,
            "referencia": producto.referencia,
            "unidad": producto.unidad,
            "costo": producto.costo.valor,
            "precio_venta": producto.precio_venta.valor,
            "impuesto_tarifa": producto.impuesto_tarifa,
            "stock": producto.stock,
            "stock_minimo": producto.stock_minimo,
            "ubicacion": producto.ubicacion,
            "proveedor_id": producto.proveedor_id,
            "activo": 1 if producto.activo else 0,
        }
