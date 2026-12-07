# -*- coding: utf-8 -*-
"""
Traductores entre las entidades del dominio y las filas de SQLite.

Todo el conocimiento de que columna corresponde a que atributo vive aqui: es la
unica capa que sabe que el stock es una columna REAL o que el costo se guarda
como numero y no como Dinero.
"""
from __future__ import annotations

from datetime import datetime

from dominio.dinero import Dinero
from dominio.facturas import DatosCliente, Factura, LineaFactura
from dominio.inventario import Movimiento
from dominio.productos import Producto

FORMATO = "%Y-%m-%d %H:%M:%S"


def a_texto(valor) -> str:
    if isinstance(valor, datetime):
        return valor.strftime(FORMATO)
    return valor or datetime.now().strftime(FORMATO)


def a_fecha(valor) -> datetime:
    if isinstance(valor, datetime):
        return valor
    for formato in (FORMATO, "%Y-%m-%d"):
        try:
            return datetime.strptime(str(valor)[:19], formato)
        except ValueError:
            continue
    return datetime.now()


def producto_desde_fila(fila: dict) -> Producto:
    return Producto(
        id=fila["id"],
        codigo_barras=fila["codigo_barras"],
        nombre=fila["nombre"],
        descripcion=fila.get("descripcion") or "",
        categoria=fila.get("categoria") or "General",
        marca=fila.get("marca") or "",
        referencia=fila.get("referencia") or "",
        unidad=fila.get("unidad") or "Unidad",
        costo=Dinero.desde(fila.get("costo") or 0),
        precio_venta=Dinero.desde(fila.get("precio_venta") or 0),
        impuesto_tarifa=float(fila.get("impuesto_tarifa") or 0),
        stock=float(fila.get("stock") or 0),
        stock_minimo=float(fila.get("stock_minimo") or 0),
        ubicacion=fila.get("ubicacion") or "",
        proveedor_id=fila.get("proveedor_id"),
        activo=bool(fila.get("activo", 1)))


def producto_a_columnas(producto: Producto) -> dict:
    return {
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
        "activo": 1 if producto.activo else 0}


def movimiento_desde_fila(fila: dict) -> Movimiento:
    return Movimiento(
        id=fila["id"],
        producto_id=fila["producto_id"],
        tipo=fila["tipo"],
        cantidad=float(fila["cantidad"]),
        costo_unitario=Dinero.desde(fila.get("costo_unitario") or 0),
        saldo_resultante=float(fila.get("saldo") or 0),
        fecha=a_fecha(fila["fecha"]),
        referencia=fila.get("referencia") or "",
        origen=fila.get("origen") or "",
        origen_id=fila.get("origen_id"),
        usuario=fila.get("usuario") or "",
        observacion=fila.get("observacion") or "")


def factura_desde_fila(fila: dict, detalle: list) -> Factura:
    lineas = [LineaFactura(
        producto_id=d["producto_id"],
        codigo_barras=d.get("codigo_barras") or "",
        descripcion=d["descripcion"],
        cantidad=float(d["cantidad"]),
        precio_unitario=Dinero.desde(d["precio_unitario"]),
        descuento_porcentaje=float(d.get("descuento_pct") or 0),
        impuesto_tarifa=float(d.get("impuesto_tarifa") or 0),
        costo_unitario=Dinero.desde(d.get("costo_unitario") or 0),
        unidad=d.get("unidad") or "Unidad") for d in detalle]
    return Factura(
        id=fila["id"],
        numero=fila["numero"],
        cliente=DatosCliente(
            nombre=fila["cliente_nombre"],
            identificacion=fila.get("cliente_doc") or "",
            telefono=fila.get("cliente_tel") or "",
            direccion=fila.get("cliente_dir") or "",
            correo=fila.get("cliente_correo") or "",
            cliente_id=fila.get("cliente_id")),
        lineas=lineas,
        fecha=a_fecha(fila["fecha"]),
        forma_pago=fila.get("forma_pago") or "Efectivo",
        estado=fila.get("estado") or "Pagada",
        observaciones=fila.get("observaciones") or "",
        usuario=fila.get("usuario") or "",
        anulada=bool(fila.get("anulada", 0)),
        descuento_global=float(fila.get("descuento_pct") or 0))


def factura_a_columnas(factura: Factura) -> dict:
    totales = factura.totales
    return {
        "numero": factura.numero,
        "fecha": a_texto(factura.fecha),
        "cliente_id": factura.cliente.cliente_id,
        "cliente_nombre": factura.cliente.nombre,
        "cliente_doc": factura.cliente.identificacion,
        "cliente_tel": factura.cliente.telefono,
        "cliente_dir": factura.cliente.direccion,
        "cliente_correo": factura.cliente.correo,
        "subtotal": totales.subtotal.valor,
        "descuento_valor": totales.descuento.valor,
        "descuento_pct": totales.descuento_porcentaje,
        "impuesto_valor": totales.impuesto.valor,
        "impuesto_tarifa": totales.impuesto_tarifa,
        "total": totales.total.valor,
        "costo_total": totales.costo.valor,
        "utilidad": totales.utilidad.valor,
        "forma_pago": factura.forma_pago,
        "estado": factura.estado,
        "observaciones": factura.observaciones,
        "usuario": factura.usuario,
        "anulada": 1 if factura.anulada else 0,
        "creado": a_texto(factura.fecha)}


def linea_a_columnas(factura_id: int, linea: LineaFactura) -> dict:
    return {
        "factura_id": factura_id,
        "producto_id": linea.producto_id,
        "codigo_barras": linea.codigo_barras,
        "descripcion": linea.descripcion,
        "unidad": linea.unidad,
        "cantidad": linea.cantidad,
        "precio_unitario": linea.precio_unitario.valor,
        "descuento_pct": linea.descuento_porcentaje,
        "impuesto_tarifa": linea.impuesto_tarifa,
        "subtotal": linea.subtotal_bruto.valor,
        "impuesto_valor": linea.valor_impuesto.valor,
        "total": linea.total.valor,
        "costo_unitario": linea.costo_unitario.valor}
