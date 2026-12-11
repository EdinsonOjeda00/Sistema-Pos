# -*- coding: utf-8 -*-
"""
Servicio de Caja y Tesoreria (MOD-010).

Apertura con base inicial, ingresos, egresos/gastos, retiros, pagos,
arqueo y cierre con conciliacion por medio de pago.
"""
from __future__ import annotations

from typing import Optional

from config import CONFIG
from database import BD
from servicios import ErrorDatos, Seguridad, ahora, redondear


class ServicioCaja:
    """Gestion de sesiones de caja, movimientos y arqueo."""

    def __init__(self, base=BD):
        self.bd = base

    def sesion_abierta(self) -> Optional[dict]:
        return self.bd.uno(
            "SELECT * FROM cash_sessions WHERE estado='Abierta' ORDER BY id DESC LIMIT 1")

    def abrir_caja(self, base_inicial: float, usuario: str,
                   observaciones: str = "") -> dict:
        if self.sesion_abierta():
            raise ErrorDatos("Ya existe una sesion de caja abierta. Cierrala antes de abrir otra.")
        base_inicial = redondear(float(base_inicial or 0))
        if base_inicial < 0:
            raise ErrorDatos("La base inicial no puede ser negativa.")
        fecha = ahora()
        cur = self.bd.ejecutar(
            "INSERT INTO cash_sessions(fecha_apertura, usuario_apertura, base_inicial, "
            "efectivo_esperado, estado, observaciones) VALUES(?,?,?,?,?,?)",
            (fecha, usuario, base_inicial, base_inicial, "Abierta", observaciones))
        sesion_id = cur.lastrowid
        self.bd.ejecutar(
            "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, concepto, "
            "valor, origen, origen_id, usuario, observacion) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (sesion_id, fecha, "APERTURA", "Efectivo", "Base inicial de caja",
             base_inicial, "CAJA", sesion_id, usuario, observaciones))
        Seguridad(self.bd).registrar(
            usuario, "Apertura de caja", "CAJA",
            f"Sesion #{sesion_id} base {CONFIG.formatear_moneda(base_inicial)}")
        return self.obtener_sesion(sesion_id)

    def registrar_movimiento(self, tipo: str, concepto: str, valor: float,
                             medio_pago: str, usuario: str,
                             categoria_gasto: str = "General",
                             observacion: str = "") -> dict:
        sesion = self.sesion_abierta()
        if not sesion:
            raise ErrorDatos("No hay una sesion de caja abierta.")
        tipo = tipo.upper().strip()
        if tipo not in ("INGRESO", "EGRESO", "RETIRO", "PAGO"):
            raise ErrorDatos(f"Tipo de movimiento invalido: {tipo}")
        if not (concepto or "").strip():
            raise ErrorDatos("El concepto del movimiento es obligatorio.")
        valor = redondear(float(valor or 0))
        if valor <= 0:
            raise ErrorDatos("El valor debe ser mayor que cero.")

        fecha = ahora()
        es_efectivo = medio_pago.strip().lower() == "efectivo"
        try:
            self.bd.cnx.execute("BEGIN IMMEDIATE")
            cur = self.bd.ejecutar(
                "INSERT INTO cash_movements(sesion_id, fecha, tipo, medio_pago, concepto, "
                "valor, origen, origen_id, usuario, observacion) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (sesion["id"], fecha, tipo, medio_pago, concepto.strip(), valor,
                 "CAJA", sesion["id"], usuario, observacion))
            mov_id = cur.lastrowid
            if tipo == "INGRESO":
                col = "ingresos_efectivo" if es_efectivo else "ingresos_otros"
                self.bd.ejecutar(
                    f"UPDATE cash_sessions SET {col} = {col} + ? WHERE id=?",
                    (valor, sesion["id"]))
            elif tipo == "RETIRO" and es_efectivo:
                self.bd.ejecutar(
                    "UPDATE cash_sessions SET retiros = retiros + ? WHERE id=?",
                    (valor, sesion["id"]))
            elif tipo in ("EGRESO", "PAGO") and es_efectivo:
                self.bd.ejecutar(
                    "UPDATE cash_sessions SET egresos_efectivo = egresos_efectivo + ? WHERE id=?",
                    (valor, sesion["id"]))
            if tipo == "EGRESO":
                self.bd.ejecutar(
                    "INSERT INTO gastos(fecha, concepto, categoria, valor, forma_pago, "
                    "sesion_caja_id, observaciones, usuario, creado) VALUES(?,?,?,?,?,?,?,?,?)",
                    (fecha, concepto.strip(), categoria_gasto or "General", valor,
                     medio_pago, sesion["id"], observacion, usuario, fecha))
            self.bd.cnx.commit()
        except Exception:
            self.bd.cnx.rollback()
            raise
        Seguridad(self.bd).registrar(
            usuario, f"Movimiento de caja ({tipo})", "CAJA",
            f"{concepto} ({medio_pago}) por {CONFIG.formatear_moneda(valor)}")
        return {"id": mov_id, "sesion_id": sesion["id"]}

    def resumen_sesion(self, sesion_id: Optional[int] = None) -> dict:
        sesion = self.obtener_sesion(sesion_id) if sesion_id else self.sesion_abierta()
        if not sesion:
            return {"abierta": False, "sesion": None, "efectivo_esperado": 0.0,
                    "por_medio": []}
        base_ini = float(sesion["base_inicial"] or 0)
        ing_ef = float(sesion["ingresos_efectivo"] or 0)
        ing_ot = float(sesion["ingresos_otros"] or 0)
        egr_ef = float(sesion["egresos_efectivo"] or 0)
        retiros = float(sesion["retiros"] or 0)
        efectivo_esperado = redondear(base_ini + ing_ef - egr_ef - retiros)

        por_medio = self.bd.todos("""
            SELECT medio_pago,
                   COALESCE(SUM(CASE WHEN tipo='INGRESO' THEN valor ELSE 0 END), 0) AS ingresos,
                   COALESCE(SUM(CASE WHEN tipo IN ('EGRESO','RETIRO','PAGO') THEN valor ELSE 0 END), 0) AS egresos
            FROM cash_movements
            WHERE sesion_id=? AND tipo <> 'APERTURA'
            GROUP BY medio_pago
            ORDER BY ingresos DESC""", (sesion["id"],))
        return {
            "abierta": sesion["estado"] == "Abierta",
            "sesion": sesion,
            "base_inicial": base_ini,
            "ingresos_efectivo": ing_ef,
            "ingresos_otros": ing_ot,
            "egresos_efectivo": egr_ef,
            "retiros": retiros,
            "efectivo_esperado": efectivo_esperado,
            "por_medio": por_medio,
        }

    def cerrar_caja(self, efectivo_contado: float, usuario: str,
                    observaciones: str = "") -> dict:
        sesion = self.sesion_abierta()
        if not sesion:
            raise ErrorDatos("No hay una sesion de caja abierta para cerrar.")
        resumen = self.resumen_sesion(sesion["id"])
        esperado = resumen["efectivo_esperado"]
        contado = redondear(float(efectivo_contado or 0))
        diferencia = redondear(contado - esperado)
        obs_final = ((sesion.get("observaciones") or "") + " | " + (observaciones or "")).strip(" |")
        self.bd.ejecutar(
            "UPDATE cash_sessions SET fecha_cierre=?, usuario_cierre=?, "
            "efectivo_esperado=?, efectivo_contado=?, diferencia=?, estado='Cerrada', "
            "observaciones=? WHERE id=?",
            (ahora(), usuario, esperado, contado, diferencia, obs_final, sesion["id"]))
        Seguridad(self.bd).registrar(
            usuario, "Cierre y arqueo de caja", "CAJA",
            f"Sesion #{sesion['id']} esperado {CONFIG.formatear_moneda(esperado)} "
            f"contado {CONFIG.formatear_moneda(contado)} dif {CONFIG.formatear_moneda(diferencia)}")
        return self.obtener_sesion(sesion["id"])

    def obtener_sesion(self, sesion_id: int) -> Optional[dict]:
        return self.bd.uno("SELECT * FROM cash_sessions WHERE id=?", (sesion_id,))

    def listar_sesiones(self, limite: int = 100) -> list:
        return self.bd.todos(
            "SELECT * FROM cash_sessions ORDER BY id DESC LIMIT ?", (limite,))

    def movimientos_sesion(self, sesion_id: int) -> list:
        return self.bd.todos(
            "SELECT * FROM cash_movements WHERE sesion_id=? ORDER BY id DESC",
            (sesion_id,))

    def listar_gastos(self, desde: str = "", hasta: str = "", limite: int = 300) -> list:
        sql = "SELECT * FROM gastos WHERE 1=1"
        params: list = []
        if desde:
            sql += " AND date(fecha) >= date(?)"
            params.append(desde)
        if hasta:
            sql += " AND date(fecha) <= date(?)"
            params.append(hasta)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.bd.todos(sql, params)
