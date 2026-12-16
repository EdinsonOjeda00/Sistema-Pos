# -*- coding: utf-8 -*-
"""Pruebas unitarias e integracion del complemento autonomo dian_colombia."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import os
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from dian_colombia.dominio import (
    DatosCalculoCufe,
    RespuestaTransmisionDian,
    calcular_cude,
    calcular_cufe,
    calcular_dv_nit,
    calcular_software_security_code,
    construir_nombre_archivo_dian,
    construir_url_qr,
    validar_nit_dv,
)
from dian_colombia.errores import (
    ErrorDuplicadoDian,
    ErrorEstadoDian,
    ErrorValidacionDian,
)
from dian_colombia.firma_xades import EmpaquetadorZipDian
from dian_colombia.servicio import ServicioFacturacionDian
from dian_colombia.transporte import ClienteSoapDian
from dian_colombia.ubl_xml import analizar_xml_dian


class _FirmadorStub:
    def firmar_xml(self, xml_bytes: bytes, ruta_certificado: str,
                   clave_certificado: str) -> bytes:
        return xml_bytes.replace(
            b"<ext:ExtensionContent />",
            b"<ext:ExtensionContent>"
            b'<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#"/>'
            b"</ext:ExtensionContent>",
            1,
        )


class _TransmisorStub:
    def __init__(self, resp_envio: RespuestaTransmisionDian,
                 resp_consulta: RespuestaTransmisionDian):
        self.resp_envio = resp_envio
        self.resp_consulta = resp_consulta

    def transmitir(self, nombre_zip: str, contenido_zip_b64: str,
                   opciones: dict) -> RespuestaTransmisionDian:
        return self.resp_envio

    def consultar_estado(self, track_id: str,
                         es_zip: bool = False) -> RespuestaTransmisionDian:
        return self.resp_consulta


def _operacion_ejemplo(ref: str = "FV-0001") -> dict:
    return {
        "referencia_externa": ref,
        "forma_pago": "Contado",
        "medio_pago": "Transferencia",
        "adquirente": {
            "tipo_identificacion": "NIT",
            "identificacion": "900555444",
            "nombre": "Climas del Norte S.A.S.",
            "correo": "facturas@climas.co",
            "responsabilidades": "O-13",
        },
        "lineas": [
            {
                "codigo": "COMP-01",
                "descripcion": "Compresor 1/2 HP",
                "unidad": "Unidad",
                "cantidad": 1,
                "precio_unitario": 200000,
                "subtotal": 200000,
                "impuesto_tarifa": 19,
                "impuesto_valor": 38000,
            }
        ],
    }


class TestDominioDianIndependiente(unittest.TestCase):
    """Valida algoritmos normativos DIAN Colombia sin dependencias externas."""

    def test_dv_nit_colombia(self) -> None:
        self.assertEqual(calcular_dv_nit("800197268"), "4")
        self.assertEqual(calcular_dv_nit("800.197.268-4"), "4")
        self.assertTrue(validar_nit_dv("800197268", "4"))
        self.assertFalse(validar_nit_dv("800197268", "9"))

    def test_cufe_cude_ssc_y_qr(self) -> None:
        datos = DatosCalculoCufe(
            numero_documento="SETP990000001",
            fecha_emision="2026-12-16",
            hora_emision="10:30:00-05:00",
            valor_bruto=Decimal("200000.00"),
            valor_iva=Decimal("38000.00"),
            valor_inc=Decimal("0.00"),
            valor_ica=Decimal("0.00"),
            valor_total=Decimal("238000.00"),
            nit_emisor="800.197.268-4",
            identificacion_adquirente="900.555.444-1",
            clave_control="fc8eac422eba16e22ffd8c6f94b3f40a6e38162c",
            tipo_ambiente="2",
        )
        esperado = hashlib.sha384(
            (
                "SETP9900000012026-12-1610:30:00-05:00200000.00"
                "0138000.00040.00030.00238000.00800197268900555444"
                "fc8eac422eba16e22ffd8c6f94b3f40a6e38162c2"
            ).encode("utf-8")
        ).hexdigest()
        cufe = calcular_cufe(datos)
        self.assertEqual(cufe, esperado)
        self.assertEqual(len(cufe), 96)
        self.assertEqual(calcular_cude(datos), esperado)
        self.assertEqual(len(calcular_software_security_code("s1", "12345", "SETP1")), 96)
        self.assertIn("catalogo-vpfe-hab.dian.gov.co", construir_url_qr(cufe, "2"))
        self.assertIn("catalogo-vpfe.dian.gov.co", construir_url_qr(cufe, "1"))

    def test_empaquetador_zip_y_soap(self) -> None:
        nom_xml, nom_zip = construir_nombre_archivo_dian("01", "800197268", 15, "26")
        self.assertEqual(nom_xml, "fv0800197268000260000000f.xml")
        self.assertEqual(nom_zip, "z0800197268000260000000f.zip")
        zip_bytes, _ = EmpaquetadorZipDian.empaquetar(b"<Invoice/>", nom_xml)
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
            tf.write(zip_bytes)
            ruta = tf.name
        try:
            with zipfile.ZipFile(ruta) as zf:
                self.assertEqual(zf.namelist(), [nom_xml])
        finally:
            os.remove(ruta)

        soap = ClienteSoapDian(ambiente="2")
        sobre = soap.construir_sobre_soap("SendTestSetAsync", {
            "fileName": nom_zip, "contentFile": "UEs=", "testSetId": "set-1",
        })
        self.assertIn("SendTestSetAsync", ET.tostring(ET.fromstring(sobre), encoding="unicode"))
        ok = soap.parsear_respuesta_soap(
            b"<Envelope><Body><SendBillSyncResponse><SendBillSyncResult>"
            b"<IsValid>true</IsValid><StatusCode>00</StatusCode>"
            b"<StatusDescription>OK</StatusDescription>"
            b"</SendBillSyncResult></SendBillSyncResponse></Body></Envelope>"
        )
        self.assertTrue(ok.es_valido)


class TestServicioDianIndependiente(unittest.TestCase):
    """Valida reglas legales, persistencia autonoma, UBL 2.1, transmision y notas."""

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="dian_ind_")
        self.svc = ServicioFacturacionDian(self._tmp)
        self.svc.actualizar_configuracion({
            "razon_social": "COMERCIALIZADORA PRUEBA S.A.S.",
            "nombre_comercial": "COMERCIALIZADORA PRUEBA S.A.S.",
            "nit": "800197268",
            "dv": "4",
            "correo": "facturacion@prueba.co",
            "modalidad": "servicio_gratuito",
            "ambiente": "2",
            "prefijo_fe": "SETP",
            "siguiente_fe": 990000001,
            "resolucion": "18760000001",
            "rango_desde": 990000000,
            "rango_hasta": 995000000,
            "software_id": "soft-guid-1234",
            "test_set_id": "test-set-999",
            "clave_tecnica": "NO-DEBE-GUARDARSE",
        })

    def tearDown(self) -> None:
        self.svc.cerrar()
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_secretos_no_se_persisten_en_disco(self) -> None:
        self.assertNotIn("clave_tecnica", self.svc.obtener_configuracion())
        with open(os.path.join(self._tmp, "dian_config.json"), "r", encoding="utf-8") as fh:
            contenido = fh.read()
        self.assertNotIn("NO-DEBE-GUARDARSE", contenido)

    def test_generacion_ubl_fe_y_pos_equivalente(self) -> None:
        op = _operacion_ejemplo("FV-100")
        self.assertTrue(self.svc.prevalidar(op)["valido"])

        fe = self.svc.generar_xml({**op, "tipo_documento": "Factura Electronica de Venta"})
        self.assertEqual(fe["codigo_tipo"], "01")
        self.assertFalse(fe["usa_cude"])
        analisis = analizar_xml_dian(fe["xml"])
        self.assertEqual(analisis["cufe"], fe["cufe"])
        self.assertEqual(analisis["total"], "238000.00")

        pos = self.svc.generar_xml({
            **op,
            "tipo_documento": "Documento Equivalente Electronico POS",
            "prefijo": "POS",
            "numero_documento": "5001",
        })
        self.assertEqual(pos["codigo_tipo"], "20")
        self.assertTrue(pos["usa_cude"])
        self.assertIn("CUDE-SHA384", pos["xml"])

    def test_cumplimiento_plan_bloqueos_y_xml_oficial(self) -> None:
        op1 = _operacion_ejemplo("FV-201")
        with self.assertRaises(ErrorEstadoDian):
            self.svc.transmitir(op1, usuario="admin")

        with self.assertRaises(ErrorValidacionDian):
            self.svc.registrar_asistido({
                "referencia_externa": "FV-201",
                "prefijo": "SETP",
                "numero_documento": "990000010",
                "estado_validacion": "Validado",
            })

        xml_ok = os.path.join(self._tmp, "attached_ok.xml")
        with open(xml_ok, "w", encoding="utf-8") as fh:
            fh.write(
                "<AttachedDocument><ID>SETP990000010</ID><UUID>cufe-oficial-99</UUID>"
                "<Description><![CDATA[<ApplicationResponse>"
                "<ResponseCode>02</ResponseCode><Description>Validado</Description>"
                "</ApplicationResponse>]]></Description></AttachedDocument>"
            )
        doc = self.svc.registrar_asistido({
            "referencia_externa": "FV-201",
            "prefijo": "SETP",
            "numero_documento": "990000010",
            "estado_validacion": "Validado",
            "ruta_xml": xml_ok,
        })
        self.assertEqual(doc["cufe"], "cufe-oficial-99")

        with self.assertRaises(ErrorDuplicadoDian):
            self.svc.registrar_asistido({
                "referencia_externa": "FV-202",
                "prefijo": "SETP",
                "numero_documento": "990000010",
                "cufe": "otro-cufe",
                "estado_validacion": "Validado",
            })

        with self.assertRaises(ErrorEstadoDian):
            self.svc.registrar_asistido({
                "referencia_externa": "FV-201",
                "prefijo": "SETP",
                "numero_documento": "990000010",
                "cufe": "cufe-oficial-99",
                "estado_validacion": "Anulado",
            })

    def test_software_propio_transmision_consulta_y_nota(self) -> None:
        self.svc.actualizar_configuracion({"modalidad": "software_propio"})
        transmisor = _TransmisorStub(
            resp_envio=RespuestaTransmisionDian(
                exitoso=True, es_valido=False, codigo_estado="66",
                descripcion_estado="En cola", mensaje_estado="ZipKey asignado",
                track_id="zip-777",
            ),
            resp_consulta=RespuestaTransmisionDian(
                exitoso=True, es_valido=True, codigo_estado="00",
                descripcion_estado="Procesado Correctamente",
                mensaje_estado="Autorizado DIAN", track_id="zip-777",
                fecha_validacion="2026-12-16 12:00:00",
            ),
        )
        svc_sp = ServicioFacturacionDian(
            self._tmp, firmador=_FirmadorStub(), transmisor=transmisor)
        try:
            env = svc_sp.transmitir(_operacion_ejemplo("FV-300"), usuario="admin")
            self.assertEqual(env["documento"]["estado_validacion"], "En validacion")

            cons = svc_sp.consultar_estado("FV-300", usuario="admin", es_zip=True)
            self.assertEqual(cons["documento"]["estado_validacion"], "Validado")

            with self.assertRaises(ErrorValidacionDian):
                svc_sp.emitir_nota("FV-300", {
                    "tipo_documento": "Nota Credito Electronica",
                    "concepto_codigo": "2",
                    "estado_validacion": "Validado",
                })

            nota = svc_sp.emitir_nota("FV-300", {
                "tipo_documento": "Nota Credito Electronica",
                "prefijo": "NC",
                "numero_documento": "1",
                "concepto_codigo": "2",
                "motivo": "Anulacion de factura electronica",
            })
            self.assertIn("CreditNote", nota["xml"])
            self.assertEqual(len(svc_sp.listar_notas("FV-300")), 1)
        finally:
            svc_sp.cerrar()


if __name__ == "__main__":
    unittest.main()
