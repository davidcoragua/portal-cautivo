# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Acceso a la base de datos BD_CH_PortalCautivo (esquema en base-de-datos/BD_CH_PortalCautivo.sql).

OWASP A1: todas las sentencias usan parámetros (?). A3: el Excel neutraliza fórmulas (inyección CSV).
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .validacion_formulario import Registro

ESQUEMA = Path(__file__).resolve().parent.parent / "base-de-datos" / "BD_CH_PortalCautivo.sql"
LIMA = timezone(timedelta(hours=-5))  # Perú no usa horario de verano


def ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AccesoDatos:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.conexion() as c:
            c.executescript(ESQUEMA.read_text(encoding="utf-8"))

    @contextmanager
    def conexion(self):
        """Una conexión por operación (seguro con el servidor multihilo)."""
        c = sqlite3.connect(self.ruta, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA journal_mode = WAL")
        c.execute("PRAGMA busy_timeout = 5000")
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    # ------------------------------------------------------------------ registro desde el portal
    def registrar_visita(self, r: Registro, *, ip: str, user_agent: str, sitio: str,
                         minutos: int, version_terminos: str) -> int:
        """Guarda visitante + dispositivo + antena + visita + consentimientos en una sola transacción.
        Devuelve el id de la visita (estado 'pendiente')."""
        t = ahora_utc()
        with self.conexion() as c:
            c.execute(
                """INSERT INTO TB_CH_PR_CHBD001_VISITANTE (tipo_documento, numero_documento, nombre, apellido, correo,
                                              celular, acepta_promociones, total_visitas, creado_en, actualizado_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                   ON CONFLICT (tipo_documento, numero_documento) DO UPDATE SET
                       nombre = excluded.nombre, apellido = excluded.apellido,
                       correo = excluded.correo, celular = excluded.celular,
                       acepta_promociones = excluded.acepta_promociones,
                       total_visitas = TB_CH_PR_CHBD001_VISITANTE.total_visitas + 1,
                       actualizado_en = excluded.actualizado_en""",
                (r.tipo_documento, r.numero_documento, r.nombre, r.apellido, r.correo,
                 r.celular, int(r.acepta_promociones), t, t),
            )
            visitante_id = c.execute(
                "SELECT id FROM TB_CH_PR_CHBD001_VISITANTE WHERE tipo_documento = ? AND numero_documento = ?",
                (r.tipo_documento, r.numero_documento),
            ).fetchone()["id"]

            dispositivo_id = None
            if r.mac:
                c.execute(
                    """INSERT INTO TB_CH_PR_CHBD001_DISPOSITIVO (mac, visitante_id, primera_conexion_en, ultima_conexion_en)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT (mac) DO UPDATE SET
                           visitante_id = excluded.visitante_id, ultima_conexion_en = excluded.ultima_conexion_en""",
                    (r.mac, visitante_id, t, t),
                )
                dispositivo_id = c.execute("SELECT id FROM TB_CH_PR_CHBD001_DISPOSITIVO WHERE mac = ?", (r.mac,)).fetchone()["id"]

            punto_acceso_id = None
            if r.ap_mac:
                c.execute("INSERT OR IGNORE INTO TB_CH_PR_CHBD001_PUNTO_ACCESO (mac, sitio) VALUES (?, ?)", (r.ap_mac, sitio or "default"))
                punto_acceso_id = c.execute("SELECT id FROM TB_CH_PR_CHBD001_PUNTO_ACCESO WHERE mac = ?", (r.ap_mac,)).fetchone()["id"]

            visita_id = c.execute(
                """INSERT INTO TB_CH_PR_CHBD001_VISITA (visitante_id, dispositivo_id, punto_acceso_id, ssid, sitio, ip, user_agent,
                                           procedencia_tipo, procedencia, minutos_otorgados, inicio_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (visitante_id, dispositivo_id, punto_acceso_id, r.ssid or None, sitio or None, ip,
                 user_agent[:300], r.procedencia_tipo, r.procedencia, minutos, t),
            ).lastrowid

            c.executemany(
                """INSERT INTO TB_CH_PR_CHBD001_CONSENTIMIENTO (visitante_id, visita_id, tipo, es_aceptado, version_terminos, ip, registrado_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (visitante_id, visita_id, "terminos", 1, version_terminos, ip, t),
                    (visitante_id, visita_id, "promociones", int(r.acepta_promociones), version_terminos, ip, t),
                ],
            )
            return visita_id

    def marcar_visita(self, visita_id: int, estado: str, *, minutos: int = 0, error: str | None = None) -> None:
        expira = None
        if estado == "autorizado" and minutos:
            expira = (datetime.now(timezone.utc) + timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.conexion() as c:
            c.execute("UPDATE TB_CH_PR_CHBD001_VISITA SET estado = ?, error = ?, expira_en = ? WHERE id = ?",
                      (estado, (error or "")[:300] or None, expira, visita_id))

    # ------------------------------------------------------------------ exportación
    def exportar_csv(self, desde: str | None = None, hasta: str | None = None) -> bytes:
        """CSV con BOM y separador ';' para que Excel (configuración Perú) lo abra directo."""
        columnas = [
            ("inicio_en", "Fecha (Lima)"), ("nombre", "Nombre"), ("apellido", "Apellido"),
            ("tipo_documento", "Tipo doc."), ("numero_documento", "Documento"), ("correo", "Correo"),
            ("celular", "Celular"), ("procedencia_tipo", "Tipo procedencia"), ("procedencia", "Procedencia"),
            ("acepta_promociones", "Acepta promociones"), ("total_visitas", "Visitas totales"),
            ("mac_dispositivo", "MAC dispositivo"), ("mac_punto_acceso", "MAC antena"),
            ("nombre_punto_acceso", "Antena"), ("ssid", "SSID"), ("ip", "IP"),
            ("minutos_otorgados", "Minutos"), ("estado", "Estado"),
        ]
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
        w.writerow([t for _, t in columnas])
        with self.conexion() as c:
            if desde and hasta:  # rango en hora de Lima
                filas = c.execute("SELECT * FROM VW_CH_PR_CHBD001_REGISTRO_VISITA WHERE date(inicio_en, '-5 hours') BETWEEN ? AND ? "
                                  "ORDER BY visita_id DESC", (desde, hasta))
            else:
                filas = c.execute("SELECT * FROM VW_CH_PR_CHBD001_REGISTRO_VISITA ORDER BY visita_id DESC")
            for fila in filas:
                w.writerow([_celda(k, fila[k]) for k, _ in columnas])
        return ("﻿" + buf.getvalue()).encode("utf-8")


def _celda(clave: str, valor) -> str:
    if valor is None:
        return ""
    if clave == "inicio_en":
        dt = datetime.strptime(valor, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(LIMA)
        return dt.strftime("%d/%m/%Y %H:%M")
    if clave == "acepta_promociones":
        return "SI" if valor else "NO"
    if clave == "celular":
        m = re.fullmatch(r"\+(591|593|595|598|51|54|55|56|57|34|52|58|1)(\d+)", str(valor))
        return f"(+{m.group(1)}) {m.group(2)}" if m else f"(+) {str(valor)[1:]}"
    s = str(valor)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s  # evita fórmulas en Excel
