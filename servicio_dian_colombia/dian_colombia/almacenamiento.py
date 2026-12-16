"""Almacenamiento SQLite autonomo del complemento de Facturacion Electronica DIAN.

Gestiona su propia base de datos independiente de cualquier POS o ERP,
enlazando operaciones mediante ``referencia_externa`` (por ejemplo numero o ID
de venta en el sistema comercial cliente).
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterable, Mapping
from typing import Any, Self

from dian_colombia.errores import ErrorDuplicadoDian
from dian_colombia.telemetria import obtener_logger, redactar_estructura

LOG = obtener_logger(__name__)

SENTENCIAS_ESQUEMA = (
    """CREATE TABLE IF NOT EXISTS dian_documents (
        id                     INTEGER PRIMARY KEY AUTOINCREMENT,
        referencia_externa     TEXT NOT NULL UNIQUE,
        tipo_documento         TEXT NOT NULL,
        prefijo                TEXT NOT NULL,
        numero_documento       TEXT NOT NULL,
        fecha_expedicion       TEXT NOT NULL,
        adquirente_nombre      TEXT NOT NULL DEFAULT '',
        adquirente_doc         TEXT NOT NULL DEFAULT '',
        subtotal               REAL NOT NULL DEFAULT 0,
        impuesto_valor         REAL NOT NULL DEFAULT 0,
        total                  REAL NOT NULL DEFAULT 0,
        cufe                   TEXT NOT NULL DEFAULT '',
        estado_validacion      TEXT NOT NULL DEFAULT 'Pendiente de emision',
        fecha_validacion       TEXT NOT NULL DEFAULT '',
        modalidad              TEXT NOT NULL DEFAULT 'servicio_gratuito',
        ambiente               TEXT NOT NULL DEFAULT '2',
        track_id               TEXT NOT NULL DEFAULT '',
        codigo_respuesta       TEXT NOT NULL DEFAULT '',
        mensaje_respuesta      TEXT NOT NULL DEFAULT '',
        ruta_pdf               TEXT NOT NULL DEFAULT '',
        ruta_xml               TEXT NOT NULL DEFAULT '',
        qr_url                 TEXT NOT NULL DEFAULT '',
        software_security_code TEXT NOT NULL DEFAULT '',
        observaciones          TEXT NOT NULL DEFAULT '',
        payload_json           TEXT NOT NULL DEFAULT '{}',
        usuario                TEXT NOT NULL DEFAULT '',
        creado                 TEXT NOT NULL,
        actualizado            TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_dd_cufe ON dian_documents(cufe)",
    "CREATE INDEX IF NOT EXISTS idx_dd_estado ON dian_documents(estado_validacion)",
    """CREATE TABLE IF NOT EXISTS dian_notes (
        id                 INTEGER PRIMARY KEY AUTOINCREMENT,
        documento_padre_id INTEGER NOT NULL REFERENCES dian_documents(id) ON DELETE CASCADE,
        referencia_externa TEXT NOT NULL,
        tipo_documento     TEXT NOT NULL,
        prefijo            TEXT NOT NULL,
        numero_documento   TEXT NOT NULL,
        fecha_expedicion   TEXT NOT NULL,
        concepto_codigo    TEXT NOT NULL,
        motivo             TEXT NOT NULL,
        subtotal           REAL NOT NULL DEFAULT 0,
        impuesto_valor     REAL NOT NULL DEFAULT 0,
        total              REAL NOT NULL DEFAULT 0,
        cude               TEXT NOT NULL DEFAULT '',
        estado_validacion  TEXT NOT NULL DEFAULT 'Pendiente de emision',
        fecha_validacion   TEXT NOT NULL DEFAULT '',
        track_id           TEXT NOT NULL DEFAULT '',
        codigo_respuesta   TEXT NOT NULL DEFAULT '',
        mensaje_respuesta  TEXT NOT NULL DEFAULT '',
        ruta_xml           TEXT NOT NULL DEFAULT '',
        ruta_pdf           TEXT NOT NULL DEFAULT '',
        qr_url             TEXT NOT NULL DEFAULT '',
        usuario            TEXT NOT NULL DEFAULT '',
        creado             TEXT NOT NULL,
        UNIQUE(tipo_documento, prefijo, numero_documento)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_dn_ref ON dian_notes(referencia_externa)",
    """CREATE TABLE IF NOT EXISTS dian_events (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        documento_id INTEGER NOT NULL REFERENCES dian_documents(id) ON DELETE CASCADE,
        fecha        TEXT NOT NULL,
        estado       TEXT NOT NULL,
        detalle      TEXT NOT NULL DEFAULT '',
        usuario      TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_de_doc ON dian_events(documento_id)",
)


class RepositorioDianSqlite:
    """Repositorio SQLite autonomo con operaciones atomicas para DIAN.

    Attributes:
        ruta_bd: Ruta absoluta o relativa al archivo SQLite del servicio DIAN.
    """

    def __init__(self, ruta_bd: str) -> None:
        """Inicializa la conexion y asegura la creacion del esquema SQLite.

        Args:
            ruta_bd: Ruta al archivo de base de datos SQLite.
        """
        self.ruta_bd = ruta_bd
        carpeta = os.path.dirname(os.path.abspath(ruta_bd))
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)
        self._conexion: sqlite3.Connection | None = None
        self.crear_esquema()

    def __enter__(self) -> Self:
        """Permite usar el repositorio como gestor de contexto."""
        return self

    def __exit__(self, _tipo: object, _valor: object, _traza: object) -> None:
        """Cierra la conexion SQLite al salir del bloque ``with``."""
        self.cerrar()

    @property
    def cnx(self) -> sqlite3.Connection:
        """Retorna la conexion SQLite activa, abriendola bajo demanda."""
        if self._conexion is None:
            self._conexion = sqlite3.connect(self.ruta_bd)
            self._conexion.row_factory = sqlite3.Row
            self._conexion.execute("PRAGMA foreign_keys = ON")
            self._conexion.execute("PRAGMA journal_mode = WAL")
        return self._conexion

    def cerrar(self) -> None:
        """Confirma cambios pendientes y cierra la conexion SQLite."""
        if self._conexion is not None:
            self._conexion.commit()
            self._conexion.close()
            self._conexion = None

    def crear_esquema(self) -> None:
        """Ejecuta las sentencias DDL idempotentes del repositorio DIAN."""
        for sentencia in SENTENCIAS_ESQUEMA:
            self.cnx.execute(sentencia)
        self.cnx.commit()

    def uno(self, sql: str, params: Iterable[object] = ()) -> dict[str, Any] | None:
        """Consulta una unica fila como diccionario o ``None``.

        Args:
            sql: Sentencia SELECT parametrizada.
            params: Parametros posicionales de la consulta.

        Returns:
            Diccionario de la fila encontrada o ``None``.
        """
        fila = self.cnx.execute(sql, tuple(params)).fetchone()
        return dict(fila) if fila else None

    def todos(self, sql: str, params: Iterable[object] = ()) -> list[dict[str, Any]]:
        """Consulta multiples filas como lista de diccionarios.

        Args:
            sql: Sentencia SELECT parametrizada.
            params: Parametros posicionales de la consulta.

        Returns:
            Lista de diccionarios representando las filas.
        """
        return [dict(fila) for fila in self.cnx.execute(sql, tuple(params)).fetchall()]

    def escalar(
        self,
        sql: str,
        params: Iterable[object] = (),
        defecto: object = 0,
    ) -> Any:
        """Obtiene el primer valor de la primera fila o un valor por defecto.

        Args:
            sql: Sentencia SELECT que retorna al menos una columna.
            params: Parametros posicionales de la consulta.
            defecto: Valor de respaldo cuando no hay resultados.

        Returns:
            Valor escalar encontrado o ``defecto``.
        """
        fila = self.cnx.execute(sql, tuple(params)).fetchone()
        if not fila or fila[0] is None:
            return defecto
        return fila[0]

    def obtener_documento(self, referencia_externa: str) -> dict[str, Any] | None:
        """Recupera un documento por su referencia externa junto con eventos y notas.

        Args:
            referencia_externa: Identificador comercial en el sistema cliente.

        Returns:
            Diccionario completo del documento o ``None`` si no existe.
        """
        documento = self.uno(
            "SELECT * FROM dian_documents WHERE referencia_externa=?",
            (referencia_externa,),
        )
        if not documento:
            return None
        documento["eventos"] = self.todos(
            "SELECT * FROM dian_events WHERE documento_id=? ORDER BY id DESC",
            (documento["id"],),
        )
        documento["notas"] = self.listar_notas(referencia_externa=referencia_externa)
        return documento

    def existe_numero_en_otra_operacion(
        self,
        referencia_externa: str,
        clave_doc: tuple[str, str, str],
    ) -> bool:
        """Verifica si ``(tipo, prefijo, numero)`` ya pertenece a otra referencia.

        Args:
            referencia_externa: Referencia actual que intenta usar el consecutivo.
            clave_doc: Tupla ``(tipo_documento, prefijo, numero_documento)``.

        Returns:
            True si existe otro documento con la misma numeracion.
        """
        tipo, prefijo, numero = clave_doc
        if not (prefijo and numero):
            return False
        fila = self.uno(
            "SELECT id FROM dian_documents "
            "WHERE tipo_documento=? AND prefijo=? AND numero_documento=? "
            "AND referencia_externa<>?",
            (tipo, prefijo, numero, referencia_externa),
        )
        return fila is not None

    def contar_notas_anulacion(self, referencia_externa: str) -> int:
        """Cuenta las notas credito o de ajuste POS asociadas a una referencia.

        Args:
            referencia_externa: Referencia externa del documento principal.

        Returns:
            Numero entero de notas de anulacion registradas.
        """
        return int(
            self.escalar(
                "SELECT COUNT(*) FROM dian_notes WHERE referencia_externa=? "
                "AND tipo_documento IN ('Nota Credito Electronica', "
                "'Nota de Ajuste Documento Equivalente POS')",
                (referencia_externa,),
                0,
            ),
        )

    def guardar_documento(self, registro: Mapping[str, Any], detalle_evento: str) -> int:
        """Inserta o actualiza un documento y registra su evento en una transaccion.

        Args:
            registro: Campos del documento electronico DIAN.
            detalle_evento: Descripcion para la bitacora de eventos.

        Returns:
            Identificador entero del documento almacenado.
        """
        existente = self.uno(
            "SELECT id FROM dian_documents WHERE referencia_externa=?",
            (registro["referencia_externa"],),
        )
        payload_crudo = registro.get("payload")
        payload_saneado = (
            redactar_estructura(payload_crudo) if isinstance(payload_crudo, Mapping) else {}
        )
        payload_txt = json.dumps(payload_saneado, ensure_ascii=False)
        try:
            self.cnx.execute("BEGIN IMMEDIATE")
            if existente:
                doc_id = self._actualizar_doc(int(existente["id"]), registro, payload_txt)
            else:
                doc_id = self._insertar_doc(registro, payload_txt)
            self._registrar_evento(
                doc_id,
                str(registro["actualizado"]),
                str(registro["estado_validacion"]),
                detalle_evento,
                str(registro["usuario"]),
            )
            self.cnx.commit()
            return doc_id
        except sqlite3.Error as error:
            self.cnx.rollback()
            LOG.error("error_guardar_documento_dian", error=str(error))
            raise

    def actualizar_estado_consulta(
        self,
        doc_id: int,
        cambios: Mapping[str, Any],
        detalle_evento: str,
    ) -> None:
        """Actualiza el estado tras consultar DIAN y deja traza del evento.

        Args:
            doc_id: ID interno del documento en SQLite.
            cambios: Diccionario con nuevo estado, fecha, respuesta y usuario.
            detalle_evento: Texto descriptivo del evento de consulta.
        """
        try:
            self.cnx.execute("BEGIN IMMEDIATE")
            self.cnx.execute(
                "UPDATE dian_documents SET estado_validacion=?, fecha_validacion=?, "
                "codigo_respuesta=?, mensaje_respuesta=?, actualizado=? WHERE id=?",
                (
                    cambios["estado_validacion"],
                    cambios["fecha_validacion"],
                    cambios["codigo_respuesta"],
                    cambios["mensaje_respuesta"],
                    cambios["actualizado"],
                    doc_id,
                ),
            )
            self._registrar_evento(
                doc_id,
                str(cambios["actualizado"]),
                str(cambios["estado_validacion"]),
                detalle_evento,
                str(cambios["usuario"]),
            )
            self.cnx.commit()
        except sqlite3.Error as error:
            self.cnx.rollback()
            LOG.error("error_actualizar_estado_dian", doc_id=doc_id, error=str(error))
            raise

    def guardar_nota(self, registro: Mapping[str, Any], detalle_evento: str) -> int:
        """Persiste una nota electronica y su evento en una sola transaccion.

        Args:
            registro: Campos de la nota electronica a insertar.
            detalle_evento: Descripcion para el historial del documento padre.

        Returns:
            Identificador entero de la nota insertada.

        Raises:
            ErrorDuplicadoDian: Si ya existe otra nota con igual tipo, prefijo y numero.
        """
        try:
            self.cnx.execute("BEGIN IMMEDIATE")
            nota_id = self._insertar_nota(registro)
            self._registrar_evento(
                int(registro["documento_padre_id"]),
                str(registro["creado"]),
                str(registro["estado_validacion"]),
                detalle_evento,
                str(registro["usuario"]),
            )
            self.cnx.commit()
            return nota_id
        except sqlite3.IntegrityError as exc:
            self.cnx.rollback()
            prefijo = registro["prefijo"]
            numero = registro["numero_documento"]
            raise ErrorDuplicadoDian(f"La nota {prefijo}-{numero} ya existe.") from exc
        except sqlite3.Error as error:
            self.cnx.rollback()
            LOG.error("error_guardar_nota_dian", error=str(error))
            raise

    def listar_documentos(
        self,
        filtro: str = "",
        estado: str = "Todos",
        limite: int = 400,
    ) -> list[dict[str, Any]]:
        """Lista documentos electronicos filtrados por texto y estado.

        Args:
            filtro: Texto a buscar en referencia, adquirente, numero o CUFE.
            estado: Estado de validacion o ``"Todos"``.
            limite: Maximo de registros retornados.

        Returns:
            Lista de documentos ordenados del mas reciente al mas antiguo.
        """
        sql = "SELECT * FROM dian_documents WHERE 1=1"
        params: list[object] = []
        if estado and estado != "Todos":
            sql += " AND estado_validacion=?"
            params.append(estado)
        if filtro:
            sql += (
                " AND (referencia_externa LIKE ? OR adquirente_nombre LIKE ? "
                "OR adquirente_doc LIKE ? OR numero_documento LIKE ? OR cufe LIKE ?)"
            )
            params += [f"%{filtro}%"] * 5
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self.todos(sql, params)

    def listar_notas(
        self,
        referencia_externa: str | None = None,
        limite: int = 200,
    ) -> list[dict[str, Any]]:
        """Lista notas electronicas opcionalmente filtradas por referencia externa.

        Args:
            referencia_externa: Referencia del documento padre opcional.
            limite: Maximo de notas retornadas.

        Returns:
            Lista de diccionarios de notas electronicas.
        """
        if referencia_externa:
            return self.todos(
                "SELECT * FROM dian_notes WHERE referencia_externa=? ORDER BY id DESC LIMIT ?",
                (referencia_externa, limite),
            )
        return self.todos(
            "SELECT * FROM dian_notes ORDER BY id DESC LIMIT ?",
            (limite,),
        )

    def resumen(self) -> dict[str, int]:
        """Calcula contadores por estado de documentos y total de notas.

        Returns:
            Diccionario con totales por estado DIAN y ``total_notas``.
        """
        conteos: dict[str, int] = {}
        for clave, estado in (
            ("pendientes", "Pendiente de emision"),
            ("emitidos", "Emitido"),
            ("en_validacion", "En validacion"),
            ("validados", "Validado"),
            ("rechazados", "Rechazado"),
            ("anulados", "Anulado"),
        ):
            conteos[clave] = int(
                self.escalar(
                    "SELECT COUNT(*) FROM dian_documents WHERE estado_validacion=?",
                    (estado,),
                    0,
                ),
            )
        conteos["total_notas"] = int(self.escalar("SELECT COUNT(*) FROM dian_notes", (), 0))
        return conteos

    def _registrar_evento(
        self,
        documento_id: int,
        fecha: str,
        estado: str,
        detalle: str,
        usuario: str,
    ) -> None:
        self.cnx.execute(
            "INSERT INTO dian_events(documento_id, fecha, estado, detalle, usuario) "
            "VALUES(?,?,?,?,?)",
            (documento_id, fecha, estado, detalle, usuario),
        )

    def _insertar_nota(self, registro: Mapping[str, Any]) -> int:
        cursor = self.cnx.execute(
            "INSERT INTO dian_notes(documento_padre_id, referencia_externa, "
            "tipo_documento, prefijo, numero_documento, fecha_expedicion, "
            "concepto_codigo, motivo, subtotal, impuesto_valor, total, cude, "
            "estado_validacion, fecha_validacion, track_id, codigo_respuesta, "
            "mensaje_respuesta, ruta_xml, ruta_pdf, qr_url, usuario, creado) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                registro["documento_padre_id"],
                registro["referencia_externa"],
                registro["tipo_documento"],
                registro["prefijo"],
                registro["numero_documento"],
                registro["fecha_expedicion"],
                registro["concepto_codigo"],
                registro["motivo"],
                registro["subtotal"],
                registro["impuesto_valor"],
                registro["total"],
                registro["cude"],
                registro["estado_validacion"],
                registro["fecha_validacion"],
                registro.get("track_id", ""),
                registro.get("codigo_respuesta", ""),
                registro.get("mensaje_respuesta", ""),
                registro["ruta_xml"],
                registro.get("ruta_pdf", ""),
                registro["qr_url"],
                registro["usuario"],
                registro["creado"],
            ),
        )
        return int(cursor.lastrowid or 0)

    def _insertar_doc(self, registro: Mapping[str, Any], payload_txt: str) -> int:
        cursor = self.cnx.execute(
            "INSERT INTO dian_documents(referencia_externa, tipo_documento, prefijo, "
            "numero_documento, fecha_expedicion, adquirente_nombre, adquirente_doc, "
            "subtotal, impuesto_valor, total, cufe, estado_validacion, fecha_validacion, "
            "modalidad, ambiente, track_id, codigo_respuesta, mensaje_respuesta, "
            "ruta_pdf, ruta_xml, qr_url, software_security_code, observaciones, "
            "payload_json, usuario, creado, actualizado) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                registro["referencia_externa"],
                registro["tipo_documento"],
                registro["prefijo"],
                registro["numero_documento"],
                registro["fecha_expedicion"],
                registro["adquirente_nombre"],
                registro["adquirente_doc"],
                registro["subtotal"],
                registro["impuesto_valor"],
                registro["total"],
                registro["cufe"],
                registro["estado_validacion"],
                registro["fecha_validacion"],
                registro["modalidad"],
                registro["ambiente"],
                registro["track_id"],
                registro["codigo_respuesta"],
                registro["mensaje_respuesta"],
                registro["ruta_pdf"],
                registro["ruta_xml"],
                registro["qr_url"],
                registro["software_security_code"],
                registro["observaciones"],
                payload_txt,
                registro["usuario"],
                registro["creado"],
                registro["actualizado"],
            ),
        )
        return int(cursor.lastrowid or 0)

    def _actualizar_doc(
        self,
        doc_id: int,
        registro: Mapping[str, Any],
        payload_txt: str,
    ) -> int:
        self.cnx.execute(
            "UPDATE dian_documents SET tipo_documento=?, prefijo=?, numero_documento=?, "
            "fecha_expedicion=?, adquirente_nombre=?, adquirente_doc=?, subtotal=?, "
            "impuesto_valor=?, total=?, cufe=?, estado_validacion=?, fecha_validacion=?, "
            "modalidad=?, ambiente=?, track_id=?, codigo_respuesta=?, mensaje_respuesta=?, "
            "ruta_pdf=?, ruta_xml=?, qr_url=?, software_security_code=?, observaciones=?, "
            "payload_json=?, usuario=?, actualizado=? WHERE id=?",
            (
                registro["tipo_documento"],
                registro["prefijo"],
                registro["numero_documento"],
                registro["fecha_expedicion"],
                registro["adquirente_nombre"],
                registro["adquirente_doc"],
                registro["subtotal"],
                registro["impuesto_valor"],
                registro["total"],
                registro["cufe"],
                registro["estado_validacion"],
                registro["fecha_validacion"],
                registro["modalidad"],
                registro["ambiente"],
                registro["track_id"],
                registro["codigo_respuesta"],
                registro["mensaje_respuesta"],
                registro["ruta_pdf"],
                registro["ruta_xml"],
                registro["qr_url"],
                registro["software_security_code"],
                registro["observaciones"],
                payload_txt,
                registro["usuario"],
                registro["actualizado"],
                doc_id,
            ),
        )
        return doc_id
