# -*- coding: utf-8 -*-
"""
Borrado del catalogo de demostracion.

Sirve al pendiente del Prompt Maestro: "Vaciar el catalogo de ejemplo sin tocar
productos reales". El criterio no es el nombre ni el rango de codigos, sino una
marca explicita en la base de datos, de modo que el borrado sea comprobable y no
una adivinanza.

Reglas que respeta:
  - Un producto marcado como demostracion se borra solo si NO tiene historial:
    sin lineas de factura, sin lineas de compra y sin movimientos que no sean
    los de su propia carga inicial (origen INVENTARIO).
  - Si tiene historial, no se borra: se desactiva. Asi la integridad
    referencial queda intacta y las facturas emitidas siguen siendo validas.
  - Los productos reales (es_demo = 0) nunca se tocan.
"""
from __future__ import annotations

from typing import Optional


class ResultadoLimpieza(dict):
    """Resumen legible de lo que hizo el borrado."""

    @property
    def total(self) -> int:
        return int(self.get("eliminados", 0)) + int(self.get("desactivados", 0))


class LimpiadorCatalogoDemo:
    """Borra el catalogo de ejemplo respetando el historial del negocio."""

    def __init__(self, conexion, repositorio_productos, seguridad=None):
        self.conexion = conexion
        self.productos = repositorio_productos
        self.seguridad = seguridad

    # ------------------------------------------------------------ consulta
    def contar(self) -> dict:
        """Cuantos productos de ejemplo hay y cuantos se pueden borrar."""
        filas = self.conexion.consultar(
            "SELECT id, nombre, codigo_barras FROM productos "
            "WHERE COALESCE(es_demo, 0) = 1 ORDER BY nombre COLLATE NOCASE")
        borrables, con_historial = [], []
        for fila in filas:
            if self.productos.tiene_historial(fila["id"]):
                con_historial.append(dict(fila))
            else:
                borrables.append(dict(fila))
        return {
            "marcados": len(filas),
            "eliminables": len(borrables),
            "con_historial": len(con_historial),
            "detalle_eliminables": borrables,
            "detalle_con_historial": con_historial,
        }

    # ------------------------------------------------------------- borrado
    def ejecutar(self, usuario: str = "", confirmado: bool = False) -> ResultadoLimpieza:
        """Ejecuta la limpieza. Exige confirmacion explicita."""
        resultado = ResultadoLimpieza(eliminados=0, desactivados=0,
                                      conservados=0, detalle=[])
        if not confirmado:
            raise ValueError("La limpieza del catalogo de demostracion "
                             "requiere confirmacion explicita.")

        estado = self.contar()

        for producto in estado["detalle_eliminables"]:
            self._borrar_movimientos_iniciales(producto["id"])
            self.conexion.ejecutar("DELETE FROM productos WHERE id=? AND "
                                   "COALESCE(es_demo, 0) = 1", (producto["id"],))
            resultado["eliminados"] += 1
            resultado["detalle"].append(
                {"accion": "eliminado", "codigo": producto["codigo_barras"],
                 "nombre": producto["nombre"]})

        for producto in estado["detalle_con_historial"]:
            self.conexion.ejecutar("UPDATE productos SET activo=0 WHERE id=? AND "
                                   "COALESCE(es_demo, 0) = 1", (producto["id"],))
            resultado["desactivados"] += 1
            resultado["detalle"].append(
                {"accion": "desactivado (tiene historial)",
                 "codigo": producto["codigo_barras"], "nombre": producto["nombre"]})

        resultado["conservados"] = self._contar_reales()

        if self.seguridad is not None and usuario:
            self.seguridad.registrar(
                usuario, "Limpieza de catalogo de demostracion", "INVENTARIO",
                f"Eliminados: {resultado['eliminados']} · "
                f"Desactivados: {resultado['desactivados']} · "
                f"Productos reales conservados: {resultado['conservados']}")
        return resultado

    # ------------------------------------------------------------- auxilio
    def _borrar_movimientos_iniciales(self, producto_id: int) -> None:
        """Quita los movimientos de la carga inicial que genera el alta."""
        self.conexion.ejecutar(
            "DELETE FROM movimientos WHERE producto_id=? "
            "AND origen IN ('INICIAL', 'INVENTARIO')",
            (producto_id,))

    def _contar_reales(self) -> int:
        return int(self.conexion.escalar(
            "SELECT COUNT(*) FROM productos WHERE COALESCE(es_demo, 0) = 0", [], 0) or 0)

    @staticmethod
    def marcar_como_demo(conexion, codigos: list) -> int:
        """Marca como demostracion los productos cuyos codigos se indiquen."""
        total = 0
        for codigo in codigos:
            cursor = conexion.ejecutar(
                "UPDATE productos SET es_demo=1 WHERE codigo_barras=?", (codigo,))
            total += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
        return total


def migrar_es_demo(conexion) -> bool:
    """
    Agrega la columna es_demo a una base ya existente.

    Devuelve True si la columna quedo disponible. Se puede llamar las veces que
    haga falta: si la columna ya existe, no hace nada.
    """
    columnas = _nombres_columnas(conexion, "productos")
    if "es_demo" in columnas:
        return True
    conexion.ejecutar("ALTER TABLE productos ADD COLUMN es_demo INTEGER NOT NULL DEFAULT 0")
    conexion.cnx.commit()
    return True


def _nombres_columnas(conexion, tabla: str) -> list:
    """Nombres de las columnas de una tabla, sea cual sea la forma de la fila."""
    filas = conexion.consultar(f"PRAGMA table_info({tabla})")
    nombres = []
    for fila in filas:
        if isinstance(fila, dict):
            nombres.append(fila.get("name"))
        else:
            nombres.append(fila[1])
    return [n for n in nombres if n]


def catalogar_demo_por_defecto(conexion, codigos: Optional[list] = None) -> int:
    """
    Marca el catalogo de ejemplo con el que se crea la base.

    Se apoya en la lista de codigos que trae el instalador. Si no se le pasa
    ninguna, no marca nada: es preferible no adivinar.
    """
    if not codigos:
        return 0
    return LimpiadorCatalogoDemo.marcar_como_demo(conexion, codigos)
