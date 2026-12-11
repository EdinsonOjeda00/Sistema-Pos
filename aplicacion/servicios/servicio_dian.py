# -*- coding: utf-8 -*-
"""
Servicio de Facturacion Electronica DIAN - Operacion Asistida (MOD-011).

Gestiona la trazabilidad de documentos electronicos emitidos mediante el
Servicio Gratuito de la DIAN, evitando duplicados, sin guardar credenciales
del portal oficial y sin simular validaciones sin evidencia oficial.
"""
from __future__ import annotations

import os
from typing import Optional

from config import CONFIG
from database import BD
from servicios import ErrorDatos, Seguridad, ahora

TIPOS_DOCUMENTO_DIAN = (
    "Factura Electronica de Venta",
    "Documento Equivalente Electronico POS",
    "Nota Credito Electronica",
    "Nota Debito Electronica",
)

ESTADOS_DIAN = (
    "Pendiente de emision",
    "Emitido",
    "En validacion",
    "Validado",
    "Rechazado",
    "Anulado",
)


class ServicioDian:
    """Registro, trazabilidad y conciliacion de documentos electronicos DIAN."""

    def __init__(self, base=BD):
        self.bd = base

    def listar_conciliacion(self, filtro: str = "", estado: str = "Todos",
                            limite: int = 400) -> list:
        """Lista ventas junto con su documento electronico asociado (si existe)."""
        sql = """
            SELECT f.id AS venta_id, f.numero AS venta_numero, f.fecha AS venta_fecha,
                   f.cliente_id, f.cliente_nombre, f.cliente_doc, f.cliente_correo,
                   f.total AS venta_total, f.anulada,
                   ed.id AS doc_id,
                   COALESCE(ed.tipo_documento, '') AS tipo_documento,
                   COALESCE(ed.prefijo, '') AS prefijo,
                   COALESCE(ed.numero_documento, '') AS numero_documento,
                   COALESCE(ed.fecha_expedicion, '') AS fecha_expedicion,
                   COALESCE(ed.cufe, '') AS cufe,
                   COALESCE(ed.estado_validacion, f.estado_dian, 'Pendiente de emision') AS estado_validacion,
                   COALESCE(ed.fecha_validacion, '') AS fecha_validacion,
                   COALESCE(ed.ruta_pdf, '') AS ruta_pdf,
                   COALESCE(ed.ruta_xml, '') AS ruta_xml,
                   COALESCE(ed.observaciones, '') AS observaciones
            FROM facturas f
            LEFT JOIN electronic_documents ed ON ed.venta_id = f.id
            WHERE 1=1
        """
        params: list = []
        if estado and estado != "Todos":
            sql += " AND COALESCE(ed.estado_validacion, f.estado_dian, 'Pendiente de emision') = ?"
            params.append(estado)
        if filtro:
            sql += (" AND (f.numero LIKE ? OR f.cliente_nombre LIKE ? OR "
                    "f.cliente_doc LIKE ? OR COALESCE(ed.numero_documento,'') LIKE ? "
                    "OR COALESCE(ed.cufe,'') LIKE ?)")
            params += [f"%{filtro}%"] * 5
        sql += " ORDER BY f.id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)

    def obtener_por_venta(self, venta_id: int) -> Optional[dict]:
        doc = self.bd.uno(
            "SELECT * FROM electronic_documents WHERE venta_id=?", (venta_id,))
        if not doc:
            return None
        doc["eventos"] = self.bd.todos(
            "SELECT * FROM document_events WHERE documento_id=? ORDER BY id DESC",
            (doc["id"],))
        return doc

    def verificar_datos_cliente(self, venta_id: int) -> dict:
        """Verifica si la venta tiene datos minimos del adquirente para emitir en DIAN."""
        f = self.bd.uno("SELECT * FROM facturas WHERE id=?", (venta_id,))
        if not f:
            raise ErrorDatos("La venta no existe.")
        faltantes = []
        if not (f.get("cliente_nombre") or "").strip():
            faltantes.append("Nombre o razon social del cliente")
        if f.get("cliente_nombre", "").strip().lower() != "consumidor final":
            if not (f.get("cliente_doc") or "").strip():
                faltantes.append("Numero de identificacion / NIT")
            if not (f.get("cliente_correo") or "").strip():
                faltantes.append("Correo electronico para envio de representacion grafica")
        return {
            "venta": f,
            "completo": len(faltantes) == 0,
            "faltantes": faltantes,
        }

    def registrar_documento(self, venta_id: int, datos: dict, usuario: str) -> dict:
        """Registra o actualiza el documento electronico asociado a una venta sin duplicar."""
        venta = self.bd.uno("SELECT * FROM facturas WHERE id=?", (venta_id,))
        if not venta:
            raise ErrorDatos("La venta indicada no existe.")
        if venta["anulada"] and datos.get("estado_validacion") not in ("Anulado", "Rechazado"):
            raise ErrorDatos("La venta esta anulada; solo puede registrarse como Anulado o Nota Credito.")

        tipo = datos.get("tipo_documento") or CONFIG.get(
            "dian_tipo_defecto", "Factura Electronica de Venta")
        if tipo not in TIPOS_DOCUMENTO_DIAN:
            raise ErrorDatos(f"Tipo de documento invalido: {tipo}")

        estado = datos.get("estado_validacion") or "Emitido"
        if estado not in ESTADOS_DIAN:
            raise ErrorDatos(f"Estado DIAN invalido: {estado}")

        prefijo = (datos.get("prefijo") or "").strip()
        numero = (datos.get("numero_documento") or "").strip()
        fecha_exp = (datos.get("fecha_expedicion") or "").strip() or ahora()[:10]
        cufe = (datos.get("cufe") or "").strip()
        fecha_val = (datos.get("fecha_validacion") or "").strip()
        ruta_pdf = (datos.get("ruta_pdf") or "").strip()
        ruta_xml = (datos.get("ruta_xml") or "").strip()
        obs = (datos.get("observaciones") or "").strip()

        if estado != "Pendiente de emision" and (not prefijo or not numero):
            raise ErrorDatos("Debe ingresar el prefijo y el numero del documento tributario.")

        # Regla critica Sec. 14.4: no marcar como Validado sin evidencia oficial
        if estado == "Validado":
            tiene_evidencia = bool(cufe) or (bool(ruta_xml) and os.path.exists(ruta_xml))
            if not tiene_evidencia:
                raise ErrorDatos(
                    "No se puede marcar como 'Validado' sin evidencia oficial: "
                    "registre el CUFE/CUDE o adjunte el XML oficial de validacion.")
            if not fecha_val:
                fecha_val = ahora()

        if ruta_pdf and not os.path.exists(ruta_pdf):
            raise ErrorDatos("La ruta del archivo PDF indicada no existe.")
        if ruta_xml and not os.path.exists(ruta_xml):
            raise ErrorDatos("La ruta del archivo XML indicada no existe.")

        existente = self.bd.uno(
            "SELECT * FROM electronic_documents WHERE venta_id=?", (venta_id,))

        # Evitar colision de prefijo+numero en otra venta distinta
        if prefijo and numero:
            dup = self.bd.uno(
                "SELECT id, venta_id FROM electronic_documents "
                "WHERE prefijo=? AND numero_documento=? AND tipo_documento=? AND venta_id<>?",
                (prefijo, numero, tipo, venta_id))
            if dup:
                raise ErrorDatos(
                    f"El documento {tipo} {prefijo}-{numero} ya esta asociado a otra venta.")

        fecha_reg = ahora()
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            if existente:
                doc_id = existente["id"]
                self.bd.ejecutar(
                    "UPDATE electronic_documents SET tipo_documento=?, prefijo=?, "
                    "numero_documento=?, fecha_expedicion=?, cufe=?, estado_validacion=?, "
                    "fecha_validacion=?, ruta_pdf=?, ruta_xml=?, observaciones=?, "
                    "usuario=?, actualizado=? WHERE id=?",
                    (tipo, prefijo, numero, fecha_exp, cufe, estado, fecha_val,
                     ruta_pdf, ruta_xml, obs, usuario, fecha_reg, doc_id))
            else:
                cur = self.bd.ejecutar(
                    "INSERT INTO electronic_documents(venta_id, tipo_documento, prefijo, "
                    "numero_documento, fecha_expedicion, cufe, estado_validacion, "
                    "fecha_validacion, ruta_pdf, ruta_xml, observaciones, usuario, "
                    "creado, actualizado) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (venta_id, tipo, prefijo, numero, fecha_exp, cufe, estado,
                     fecha_val, ruta_pdf, ruta_xml, obs, usuario, fecha_reg, fecha_reg))
                doc_id = cur.lastrowid

            self.bd.ejecutar(
                "INSERT INTO document_events(documento_id, fecha, estado, detalle, usuario) "
                "VALUES(?,?,?,?,?)",
                (doc_id, fecha_reg, estado,
                 f"{tipo} {prefijo}-{numero} | CUFE: {cufe or '-'} | {obs}", usuario))
            self.bd.ejecutar(
                "UPDATE facturas SET estado_dian=? WHERE id=?", (estado, venta_id))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise

        if numero.isdigit() and prefijo == CONFIG.get("dian_prefijo", "FE"):
            sig = max(CONFIG.entero("dian_siguiente", 1), int(numero) + 1)
            CONFIG.set("dian_siguiente", sig)
            CONFIG.guardar()

        Seguridad(self.bd).registrar(
            usuario, f"Registro DIAN ({estado})", "DIAN",
            f"Venta {venta['numero']} -> {tipo} {prefijo}-{numero}")
        return self.obtener_por_venta(venta_id)

    def resumen(self) -> dict:
        pendientes = int(self.bd.escalar(
            "SELECT COUNT(*) FROM facturas WHERE anulada=0 "
            "AND COALESCE(estado_dian, 'Pendiente de emision')='Pendiente de emision'",
            (), 0))
        validados = int(self.bd.escalar(
            "SELECT COUNT(*) FROM electronic_documents WHERE estado_validacion='Validado'",
            (), 0))
        rechazados = int(self.bd.escalar(
            "SELECT COUNT(*) FROM electronic_documents WHERE estado_validacion='Rechazado'",
            (), 0))
        return {"pendientes": pendientes, "validados": validados, "rechazados": rechazados}
