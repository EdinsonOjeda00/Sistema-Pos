# -*- coding: utf-8 -*-
"""Pruebas E2E HTTP del servidor independiente y del SDK ClienteHttpDian."""
from __future__ import annotations

import shutil
import tempfile
import threading
import unittest

from dian_colombia.cliente_http import ClienteHttpDian
from dian_colombia.errores import ErrorDian
from dian_colombia.servidor import crear_servidor_dian
from tests.test_dominio_y_servicio import _operacion_ejemplo


class TestApiHttpIndependiente(unittest.TestCase):
    """Levanta ServidorApiDian en puerto efimero y prueba todos los flujos via HTTP."""

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="dian_http_")
        self.api_key = "token-servicio-independiente"
        self.servidor = crear_servidor_dian(
            carpeta_datos=self._tmp,
            host="127.0.0.1",
            puerto=0,
            opciones={"api_key": self.api_key},
        )
        host, puerto = self.servidor.server_address
        self.url_base = f"http://{host}:{puerto}"
        self._hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self._hilo.start()
        self.cliente = ClienteHttpDian(self.url_base, api_key=self.api_key)

    def tearDown(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()
        self._hilo.join(timeout=3)
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_auth_configuracion_y_utilidades(self) -> None:
        cliente_sin_clave = ClienteHttpDian(self.url_base, api_key="")
        self.assertTrue(cliente_sin_clave.health()["ok"])
        with self.assertRaises(ErrorDian):
            cliente_sin_clave.catalogos()

        cats = self.cliente.catalogos()
        self.assertIn("01", cats["catalogos"]["tipos_documento"].values())

        cfg = self.cliente.actualizar_configuracion({
            "razon_social": "SERVICIO PRUEBA S.A.S.",
            "nit": "800197268",
            "dv": "4",
            "correo": "api@prueba.co",
            "prefijo_fe": "FE",
            "siguiente_fe": 1,
        })
        self.assertEqual(cfg["configuracion"]["nit"], "800197268")

        dv = self.cliente.calcular_dv("800.197.268", "4")
        self.assertTrue(dv["valido"])

    def test_ciclo_e2e_xml_asistido_y_nota(self) -> None:
        self.cliente.actualizar_configuracion({
            "razon_social": "SERVICIO PRUEBA S.A.S.",
            "nit": "800197268",
            "dv": "4",
            "correo": "api@prueba.co",
            "modalidad": "servicio_gratuito",
            "prefijo_fe": "FE",
            "siguiente_fe": 10,
        })
        op = _operacion_ejemplo("VENTA-EXT-01")

        pre = self.cliente.prevalidar(op)
        self.assertTrue(pre["prevalidacion"]["valido"])

        gen = self.cliente.generar_xml(op)
        cufe = gen["resultado"]["cufe"]
        ver = self.cliente.verificar_xml(gen["resultado"]["xml"])
        self.assertEqual(ver["analisis"]["cufe"], cufe)

        # Transmision directa bloqueada en servicio_gratuito (409).
        with self.assertRaises(ErrorDian):
            self.cliente.transmitir(op)

        reg = self.cliente.registrar_asistido({
            "referencia_externa": "VENTA-EXT-01",
            "prefijo": "FE",
            "numero_documento": "10",
            "cufe": cufe,
            "estado_validacion": "Validado",
            "adquirente": op["adquirente"],
            "subtotal": 200000,
            "impuesto_valor": 38000,
            "total": 238000,
            "payload": op,
        })
        self.assertEqual(reg["documento"]["estado_validacion"], "Validado")

        obtenido = self.cliente.obtener_documento("VENTA-EXT-01")
        self.assertEqual(obtenido["documento"]["cufe"], cufe)

        nota = self.cliente.emitir_nota({
            "referencia_externa": "VENTA-EXT-01",
            "tipo_documento": "Nota Credito Electronica",
            "prefijo": "NC",
            "numero_documento": "1",
            "concepto_codigo": "1",
            "motivo": "Devolucion parcial",
        })
        self.assertEqual(nota["nota"]["concepto_codigo"], "1")
        self.assertEqual(self.cliente.listar_notas("VENTA-EXT-01")["total"], 1)


if __name__ == "__main__":
    unittest.main()
