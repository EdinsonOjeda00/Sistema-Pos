# -*- coding: utf-8 -*-
"""
Servicio de Cartera: Cuentas por Cobrar (MOD-012) y Cuentas por Pagar (MOD-013).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from config import CONFIG
from database import BD
from servicios import ErrorDatos, Seguridad, ahora, hoy, redondear


class ServicioCartera:
    """Gestion de cartera de clientes (CxC) y obligaciones con proveedores (CxP)."""

    def __init__(self, base=BD):
        self.bd = base

    # ========================================================== CUENTAS POR COBRAR
    def listar_cxc(self, filtro: str = "", solo_pendientes: bool = False) -> list:
        sql = "SELECT * FROM accounts_receivable WHERE estado <> 'Anulada'"
        params: list = []
        if solo_pendientes:
            sql += " AND saldo_pendiente > 0"
        if filtro:
            sql += " AND (cliente_nombre LIKE ? OR numero_documento LIKE ?)"
            params += [f"%{filtro}%", f"%{filtro}%"]
        sql += " ORDER BY saldo_pendiente DESC, date(fecha_vencimiento) ASC, id DESC"
        filas = self.bd.todos(sql, params)
        fecha_hoy = hoy()
        for f in filas:
            if float(f["saldo_pendiente"] or 0) > 0 and f["fecha_vencimiento"] < fecha_hoy:
                f["vencida"] = True
            else:
                f["vencida"] = False
        return filas

    def crear_cxc_manual(self, cliente_id: Optional[int], cliente_nombre: str,
                         numero_documento: str, valor: float,
                         fecha_vencimiento: str, usuario: str,
                         observaciones: str = "") -> int:
        if not (cliente_nombre or "").strip():
            raise ErrorDatos("Debe indicar el cliente.")
        valor = redondear(float(valor or 0))
        if valor <= 0:
            raise ErrorDatos("El valor de la obligacion debe ser mayor a cero.")
        cur = self.bd.ejecutar(
            "INSERT INTO accounts_receivable(factura_id, cliente_id, cliente_nombre, "
            "numero_documento, fecha_emision, fecha_vencimiento, valor_original, "
            "saldo_pendiente, estado, observaciones) VALUES(NULL,?,?,?,?,?,?,?,?,?)",
            (cliente_id, cliente_nombre.strip(), numero_documento.strip() or "CXC-MANUAL",
             hoy(), fecha_vencimiento or (date.today() + timedelta(days=30)).strftime("%Y-%m-%d"),
             valor, valor, "Pendiente", observaciones))
        Seguridad(self.bd).registrar(
            usuario, "Registro cuenta por cobrar", "CARTERA",
            f"{cliente_nombre} ({numero_documento}) por {CONFIG.formatear_moneda(valor)}")
        return cur.lastrowid

    def registrar_abono_cxc(self, cuenta_id: int, valor: float, medio_pago: str,
                            usuario: str, observacion: str = "") -> dict:
        cuenta = self.bd.uno("SELECT * FROM accounts_receivable WHERE id=?", (cuenta_id,))
        if not cuenta:
            raise ErrorDatos("La cuenta por cobrar no existe.")
        if cuenta["estado"] == "Anulada":
            raise ErrorDatos("La cuenta por cobrar esta anulada.")
        saldo = float(cuenta["saldo_pendiente"] or 0)
        valor = redondear(float(valor or 0))
        if valor <= 0:
            raise ErrorDatos("El valor del abono debe ser mayor a cero.")
        if valor > saldo + 0.01:
            raise ErrorDatos(
                f"El abono ({CONFIG.formatear_moneda(valor)}) supera el saldo pendiente "
                f"({CONFIG.formatear_moneda(saldo)}).")
        nuevo_saldo = max(0.0, redondear(saldo - valor))
        nuevo_estado = "Pagada" if nuevo_saldo <= 0.01 else "Parcial"
        if nuevo_saldo <= 0.01:
            nuevo_saldo = 0.0
        prefijo = CONFIG.get("recibo_caja_prefijo", "RC") or "RC"
        recibo = f"{prefijo}-{self.bd.siguiente_consecutivo('recibo_caja'):06d}"
        fecha = ahora()

        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            sesion = self.bd.uno(
                "SELECT id FROM cash_sessions WHERE estado='Abierta' ORDER BY id DESC LIMIT 1")
            sesion_id = sesion["id"] if sesion else None
            self.bd.ejecutar(
                "INSERT INTO receivable_payments(cuenta_id, recibo_numero, fecha, "
                "medio_pago, valor, sesion_caja_id, usuario, observacion) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (cuenta_id, recibo, fecha, medio_pago, valor, sesion_id, usuario, observacion))
            self.bd.ejecutar(
                "UPDATE accounts_receivable SET saldo_pendiente=?, estado=? WHERE id=?",
                (nuevo_saldo, nuevo_estado, cuenta_id))
            if cuenta.get("factura_id"):
                self.bd.ejecutar(
                    "UPDATE facturas SET saldo_pendiente=?, estado=? WHERE id=?",
                    (nuevo_saldo, "Pagada" if nuevo_saldo == 0 else "Credito",
                     cuenta["factura_id"]))
            if sesion_id:
                self.bd.ejecutar(
                    "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, "
                    "concepto, valor, origen, origen_id, usuario, observacion) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (sesion_id, fecha, "INGRESO", medio_pago,
                     f"Abono CxC {recibo} ({cuenta['numero_documento']})",
                     valor, "CXC", cuenta_id, usuario, cuenta["cliente_nombre"]))
                col = ("ingresos_efectivo"
                       if medio_pago.strip().lower() == "efectivo" else "ingresos_otros")
                self.bd.ejecutar(
                    f"UPDATE cash_sessions SET {col} = {col} + ? WHERE id=?",
                    (valor, sesion_id))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise

        Seguridad(self.bd).registrar(
            usuario, "Abono cuenta por cobrar", "CARTERA",
            f"{recibo} - {cuenta['cliente_nombre']} por {CONFIG.formatear_moneda(valor)}")
        return {"recibo": recibo, "saldo_pendiente": nuevo_saldo, "estado": nuevo_estado}

    def pagos_cxc(self, cuenta_id: int) -> list:
        return self.bd.todos(
            "SELECT * FROM receivable_payments WHERE cuenta_id=? ORDER BY id DESC",
            (cuenta_id,))

    def resumen_cxc(self) -> dict:
        total = float(self.bd.escalar(
            "SELECT COALESCE(SUM(saldo_pendiente),0) FROM accounts_receivable "
            "WHERE estado <> 'Anulada' AND saldo_pendiente > 0", (), 0.0))
        vencido = float(self.bd.escalar(
            "SELECT COALESCE(SUM(saldo_pendiente),0) FROM accounts_receivable "
            "WHERE estado <> 'Anulada' AND saldo_pendiente > 0 "
            "AND date(fecha_vencimiento) < date(?)", (hoy(),), 0.0))
        cantidad = int(self.bd.escalar(
            "SELECT COUNT(*) FROM accounts_receivable "
            "WHERE estado <> 'Anulada' AND saldo_pendiente > 0", (), 0))
        return {"total": total, "vencido": vencido, "cantidad": cantidad}

    # ========================================================== CUENTAS POR PAGAR
    def listar_cxp(self, filtro: str = "", solo_pendientes: bool = False) -> list:
        sql = "SELECT * FROM accounts_payable WHERE estado <> 'Anulada'"
        params: list = []
        if solo_pendientes:
            sql += " AND saldo_pendiente > 0"
        if filtro:
            sql += " AND (proveedor_nombre LIKE ? OR numero_documento LIKE ?)"
            params += [f"%{filtro}%", f"%{filtro}%"]
        sql += " ORDER BY saldo_pendiente DESC, date(fecha_vencimiento) ASC, id DESC"
        filas = self.bd.todos(sql, params)
        fecha_hoy = hoy()
        for f in filas:
            f["vencida"] = bool(
                float(f["saldo_pendiente"] or 0) > 0 and f["fecha_vencimiento"] < fecha_hoy)
        return filas

    def crear_cxp_manual(self, proveedor_id: Optional[int], proveedor_nombre: str,
                         numero_documento: str, valor: float,
                         fecha_vencimiento: str, usuario: str,
                         observaciones: str = "") -> int:
        if not (proveedor_nombre or "").strip():
            raise ErrorDatos("Debe indicar el proveedor.")
        valor = redondear(float(valor or 0))
        if valor <= 0:
            raise ErrorDatos("El valor de la obligacion debe ser mayor a cero.")
        cur = self.bd.ejecutar(
            "INSERT INTO accounts_payable(compra_id, proveedor_id, proveedor_nombre, "
            "numero_documento, fecha_emision, fecha_vencimiento, valor_original, "
            "saldo_pendiente, estado, observaciones) VALUES(NULL,?,?,?,?,?,?,?,?,?)",
            (proveedor_id, proveedor_nombre.strip(),
             numero_documento.strip() or "CXP-MANUAL", hoy(),
             fecha_vencimiento or (date.today() + timedelta(days=30)).strftime("%Y-%m-%d"),
             valor, valor, "Pendiente", observaciones))
        Seguridad(self.bd).registrar(
            usuario, "Registro cuenta por pagar", "CARTERA",
            f"{proveedor_nombre} ({numero_documento}) por {CONFIG.formatear_moneda(valor)}")
        return cur.lastrowid

    def registrar_pago_cxp(self, cuenta_id: int, valor: float, medio_pago: str,
                           usuario: str, observacion: str = "") -> dict:
        cuenta = self.bd.uno("SELECT * FROM accounts_payable WHERE id=?", (cuenta_id,))
        if not cuenta:
            raise ErrorDatos("La cuenta por pagar no existe.")
        saldo = float(cuenta["saldo_pendiente"] or 0)
        valor = redondear(float(valor or 0))
        if valor <= 0:
            raise ErrorDatos("El valor del pago debe ser mayor a cero.")
        if valor > saldo + 0.01:
            raise ErrorDatos(
                f"El pago ({CONFIG.formatear_moneda(valor)}) supera el saldo pendiente "
                f"({CONFIG.formatear_moneda(saldo)}).")
        nuevo_saldo = max(0.0, redondear(saldo - valor))
        nuevo_estado = "Pagada" if nuevo_saldo <= 0.01 else "Parcial"
        if nuevo_saldo <= 0.01:
            nuevo_saldo = 0.0
        comp = f"PP-{self.bd.siguiente_consecutivo('pago_proveedor'):06d}"
        fecha = ahora()

        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            sesion = self.bd.uno(
                "SELECT id FROM cash_sessions WHERE estado='Abierta' ORDER BY id DESC LIMIT 1")
            sesion_id = sesion["id"] if sesion else None
            self.bd.ejecutar(
                "INSERT INTO payable_payments(cuenta_id, comprobante_numero, fecha, "
                "medio_pago, valor, sesion_caja_id, usuario, observacion) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (cuenta_id, comp, fecha, medio_pago, valor, sesion_id, usuario, observacion))
            self.bd.ejecutar(
                "UPDATE accounts_payable SET saldo_pendiente=?, estado=? WHERE id=?",
                (nuevo_saldo, nuevo_estado, cuenta_id))
            if cuenta.get("compra_id"):
                self.bd.ejecutar(
                    "UPDATE compras SET saldo_pendiente=? WHERE id=?",
                    (nuevo_saldo, cuenta["compra_id"]))
            if sesion_id and medio_pago.strip().lower() == "efectivo":
                self.bd.ejecutar(
                    "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, "
                    "concepto, valor, origen, origen_id, usuario, observacion) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (sesion_id, fecha, "PAGO", medio_pago,
                     f"Pago CxP {comp} ({cuenta['numero_documento']})",
                     valor, "CXP", cuenta_id, usuario, cuenta["proveedor_nombre"]))
                self.bd.ejecutar(
                    "UPDATE cash_sessions SET egresos_efectivo = egresos_efectivo + ? "
                    "WHERE id=?", (valor, sesion_id))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise

        Seguridad(self.bd).registrar(
            usuario, "Pago cuenta por pagar", "CARTERA",
            f"{comp} - {cuenta['proveedor_nombre']} por {CONFIG.formatear_moneda(valor)}")
        return {"comprobante": comp, "saldo_pendiente": nuevo_saldo, "estado": nuevo_estado}

    def pagos_cxp(self, cuenta_id: int) -> list:
        return self.bd.todos(
            "SELECT * FROM payable_payments WHERE cuenta_id=? ORDER BY id DESC",
            (cuenta_id,))

    def resumen_cxp(self) -> dict:
        total = float(self.bd.escalar(
            "SELECT COALESCE(SUM(saldo_pendiente),0) FROM accounts_payable "
            "WHERE estado <> 'Anulada' AND saldo_pendiente > 0", (), 0.0))
        vencido = float(self.bd.escalar(
            "SELECT COALESCE(SUM(saldo_pendiente),0) FROM accounts_payable "
            "WHERE estado <> 'Anulada' AND saldo_pendiente > 0 "
            "AND date(fecha_vencimiento) < date(?)", (hoy(),), 0.0))
        cantidad = int(self.bd.escalar(
            "SELECT COUNT(*) FROM accounts_payable "
            "WHERE estado <> 'Anulada' AND saldo_pendiente > 0", (), 0))
        return {"total": total, "vencido": vencido, "cantidad": cantidad}
