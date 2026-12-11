import os
import shutil
import tempfile
import unittest

import config
import database
import servicios
from aplicacion.servicios.servicio_caja import ServicioCaja
from aplicacion.servicios.servicio_cartera import ServicioCartera
from aplicacion.servicios.servicio_cotizaciones import ServicioCotizaciones
from aplicacion.servicios.servicio_dian import ServicioDian


class TestPlanMaestro(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.mkdtemp(prefix="pos_test_")
        cls._orig_db = database.BD
        database.BD = os.path.join(cls._tmp_dir, "test_pos.db")
        bd = database.BaseDatos()
        bd.crear_esquema()
        bd.cerrar()
        cls.caja = ServicioCaja()
        cls.cartera = ServicioCartera()
        cls.cotizaciones = ServicioCotizaciones()
        cls.dian = ServicioDian()

    @classmethod
    def tearDownClass(cls) -> None:
        database.BD = cls._orig_db
        shutil.rmtree(cls._tmp_dir, ignore_errors=True)

    def _crear_producto_prueba(self, codigo: str = "TEST-001", stock: float = 20.0) -> int:
        inv = servicios.Inventario()
        return inv.guardar_producto(
            {
                "codigo": codigo,
                "codigo_barras": codigo,
                "nombre": f"Producto {codigo}",
                "descripcion": "Producto de prueba",
                "categoria": "General",
                "costo": 1000.0,
                "precio_venta": 2000.0,
                "impuesto_pct": 19.0,
                "stock": stock,
                "stock_minimo": 5.0,
            }
        )

    def test_01_caja_apertura_movimientos_y_cierre(self) -> None:
        if self.caja.sesion_abierta():
            self.caja.cerrar_caja(efectivo_contado=0.0, usuario="admin", observaciones="Cierre previo")
        sesion = self.caja.abrir_caja(base_inicial=100000.0, usuario="admin", observaciones="Inicio")
        self.assertEqual(sesion["estado"], "Abierta")
        self.caja.registrar_movimiento(
            tipo="ingreso",
            concepto="Ingreso manual",
            valor=25000.0,
            medio_pago="Efectivo",
            usuario="admin",
        )
        self.caja.registrar_movimiento(
            tipo="egreso",
            concepto="Compra papeleria",
            valor=10000.0,
            medio_pago="Efectivo",
            usuario="admin",
        )
        cierre = self.caja.cerrar_caja(efectivo_contado=115000.0, usuario="admin", observaciones="Cierre")
        self.assertEqual(cierre["estado"], "Cerrada")
        self.assertAlmostEqual(cierre["diferencia"], 0.0, places=2)

    def test_02_cotizacion_calculo_conversion_y_no_duplicacion(self) -> None:
        import uuid
        sufijo = uuid.uuid4().hex[:8]
        prod_id = self._crear_producto_prueba(f"COT-{sufijo}", stock=15.0)
        prod = database.BaseDatos().uno("SELECT * FROM productos WHERE id=?", (prod_id,))
        linea = ServicioCotizaciones.calcular_linea(prod, cantidad=3.0, descuento_pct=0.0)
        cot = self.cotizaciones.guardar(
            datos={
                "cliente_id": None,
                "cliente_nombre": "Cliente Prueba",
                "cliente_documento": "900123456",
                "fecha": "2026-12-11",
                "fecha_vencimiento": "2026-12-20",
                "estado": "Aceptada",
            },
            lineas=[linea],
            usuario="admin",
        )
        self.assertGreater(cot["id"], 0)
        venta = self.cotizaciones.convertir_a_venta(cot["id"], usuario="admin", forma_pago="Efectivo")
        self.assertGreater(venta["id"], 0)

        prod_post = database.BaseDatos().uno("SELECT * FROM productos WHERE id=?", (prod_id,))
        self.assertAlmostEqual(float(prod_post["stock"]), 12.0, places=2)

        with self.assertRaises(servicios.ErrorDatos):
            self.cotizaciones.convertir_a_venta(cot["id"], usuario="admin", forma_pago="Efectivo")

    def test_03_dian_registro_y_trazabilidad(self) -> None:
        import uuid
        sufijo = uuid.uuid4().hex[:8]
        prod_id = self._crear_producto_prueba(f"DIAN-{sufijo}", stock=10.0)
        prod = database.BaseDatos().uno("SELECT * FROM productos WHERE id=?", (prod_id,))
        linea = ServicioCotizaciones.calcular_linea(prod, cantidad=1.0)
        cot = self.cotizaciones.guardar(
            datos={
                "cliente_id": None,
                "cliente_nombre": "Consumidor Final",
                "cliente_documento": "222222222222",
                "fecha": "2026-12-11",
                "fecha_vencimiento": "2026-12-20",
                "estado": "Aceptada",
            },
            lineas=[linea],
            usuario="admin",
        )
        venta = self.cotizaciones.convertir_a_venta(cot["id"], usuario="admin", forma_pago="Efectivo")
        doc = self.dian.registrar_documento(
            venta_id=venta["id"],
            datos={
                "tipo_documento": "Factura Electronica de Venta",
                "prefijo": "FE",
                "numero_documento": f"1001-{sufijo}",
                "cufe": "abc123cufe",
                "estado_validacion": "Validado",
            },
            usuario="admin",
        )
        self.assertEqual(doc["estado_validacion"], "Validado")
        obtenido = self.dian.obtener_por_venta(venta["id"])
        self.assertIsNotNone(obtenido)
        self.assertEqual(obtenido["cufe"], "abc123cufe")

    def test_04_cartera_cxc_y_cxp(self) -> None:
        cxc_id = self.cartera.crear_cxc_manual(
            cliente_id=None,
            cliente_nombre="Cliente Credito",
            numero_documento="FAC-99",
            valor=50000.0,
            fecha_vencimiento="2026-12-30",
            usuario="admin",
        )
        res_cxc = self.cartera.registrar_abono_cxc(cxc_id, valor=20000.0, medio_pago="Transferencia", usuario="admin")
        self.assertAlmostEqual(res_cxc["saldo_pendiente"], 30000.0, places=2)

        cxp_id = self.cartera.crear_cxp_manual(
            proveedor_id=None,
            proveedor_nombre="Proveedor Norte",
            numero_documento="COMP-55",
            valor=80000.0,
            fecha_vencimiento="2026-12-25",
            usuario="admin",
        )
        res_cxp = self.cartera.registrar_pago_cxp(cxp_id, valor=80000.0, medio_pago="Transferencia", usuario="admin")
        self.assertAlmostEqual(res_cxp["saldo_pendiente"], 0.0, places=2)


if __name__ == "__main__":
    unittest.main()
