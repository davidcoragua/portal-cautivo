"""Acceso a la base de datos BD_CH_PortalCautivo (esquema en base-de-datos/BD_CH_PortalCautivo.sql)."""
from __future__ import annotations

import csv
import io
import logging
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .validacion import Registro

log = logging.getLogger("portal.base_datos")

ESQUEMA = Path(__file__).resolve().parent.parent / "base-de-datos" / "BD_CH_PortalCautivo.sql"
LIMA = timezone(timedelta(hours=-5))  # Perú no usa horario de verano


def ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class BaseDatos:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.conexion() as c:
            existe = lambda t: bool(c.execute(  # noqa: E731
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone())
            v1, v2, actual = existe("visitantes"), existe("wifi_visitante"), existe("TB_CH_PR_CHBD001_VISITANTE")
        if v1 and not actual:
            self._migrar_desde_v1()
        elif v2 and not actual:
            self._migrar_desde_v2()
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

    # ------------------------------------------------------------------ migración
    def _migrar_desde_v1(self) -> None:
        """Pasa una base con los nombres antiguos (visitantes, visitas, admin_usuarios...) al estándar
        actual (wifi_*, adm_*). Antes guarda un respaldo completo junto a la base."""
        respaldo = self._respaldar("v1")
        log.warning("⚙ Migrando la base de datos al nuevo estándar de nombres (respaldo: %s)", respaldo.name)

        c = sqlite3.connect(self.ruta, isolation_level=None)
        try:
            cols = lambda t: {f[1] for f in c.execute(f"PRAGMA table_info({t})")}  # noqa: E731
            c.execute("PRAGMA foreign_keys = OFF")
            c.execute("BEGIN")
            for sentencia in _sentencias(ESQUEMA.read_text(encoding="utf-8")):
                if "VIEW" not in sentencia.upper() and not sentencia.upper().startswith("PRAGMA"):
                    c.execute(sentencia)  # crea las tablas nuevas dentro de la transacción

            c.execute("""INSERT INTO TB_CH_PR_CHBD001_VISITANTE (id, tipo_documento, numero_documento, nombre, apellido, correo, celular,
                                                    acepta_promociones, total_visitas, creado_en, actualizado_en)
                         SELECT id, tipo_documento, numero_documento, nombre, apellido, correo, celular,
                                acepta_promociones, total_visitas, creado_en, actualizado_en FROM visitantes""")
            c.execute("""INSERT INTO TB_CH_PR_CHBD001_PUNTO_ACCESO (mac, nombre, zona, sitio, creado_en)
                         SELECT mac, nombre, zona, sitio, creado_en FROM puntos_acceso ORDER BY creado_en, mac""")
            # antenas que aparecen en visitas pero no estaban registradas
            c.execute("""INSERT OR IGNORE INTO TB_CH_PR_CHBD001_PUNTO_ACCESO (mac) SELECT DISTINCT ap_mac FROM visitas WHERE ap_mac IS NOT NULL""")
            c.execute("""INSERT INTO TB_CH_PR_CHBD001_DISPOSITIVO (id, mac, visitante_id, primera_conexion_en, ultima_conexion_en)
                         SELECT id, mac, visitante_id, primera_conexion, ultima_conexion FROM dispositivos""")
            c.execute("""INSERT INTO TB_CH_PR_CHBD001_VISITA (id, visitante_id, dispositivo_id, punto_acceso_id, ssid, sitio, ip, user_agent,
                                                 procedencia_tipo, procedencia, minutos_otorgados, estado, error, inicio_en, expira_en)
                         SELECT v.id, v.visitante_id, v.dispositivo_id, pa.id, v.ssid, v.sitio, v.ip, v.user_agent,
                                v.procedencia_tipo, v.procedencia, v.minutos_otorgados, v.estado, v.error, v.inicio, v.expira_en
                         FROM visitas v LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.mac = v.ap_mac""")
            c.execute("""INSERT INTO TB_CH_PR_CHBD001_CONSENTIMIENTO (id, visitante_id, visita_id, tipo, es_aceptado, version_terminos, ip, registrado_en)
                         SELECT id, visitante_id, visita_id, tipo, aceptado, version_terminos, ip, fecha FROM consentimientos""")

            if cols("admin_usuarios"):
                cu = cols("admin_usuarios")
                rol = "rol" if "rol" in cu else "'soporte'"
                debe = "debe_cambiar" if "debe_cambiar" in cu else "0"
                c.execute(f"""INSERT INTO TB_CH_PR_CHBD001_USUARIO (id, codigo, nombre, clave_hash, rol, es_activo, debe_cambiar_clave, creado_en, ultimo_acceso_en)
                              SELECT id, usuario, nombre, clave_hash, CASE WHEN {rol} = 'comercial' THEN 'comercial' ELSE 'soporte' END,
                                     activo, {debe}, creado_en, ultimo_acceso FROM admin_usuarios""")
            if cols("admin_sesiones"):
                c.execute("""INSERT INTO TB_CH_PR_CHBD001_SESION (token_hash, usuario_id, ip, user_agent, creado_en, expira_en)
                             SELECT token_hash, usuario_id, ip, user_agent, creada_en, expira_en FROM admin_sesiones""")
            if cols("admin_auditoria"):
                c.execute("""INSERT INTO TB_CH_PR_CHBD001_AUDITORIA (id, registrado_en, usuario_id, codigo_usuario, accion, detalle, ip)
                             SELECT id, fecha, usuario_id, usuario, accion, detalle, ip FROM admin_auditoria""")

            c.execute("DROP VIEW IF EXISTS v_registros")
            for viejo in ("consentimientos", "visitas", "dispositivos", "puntos_acceso", "visitantes",
                          "admin_sesiones", "admin_auditoria", "admin_usuarios"):
                c.execute(f"DROP TABLE IF EXISTS {viejo}")
            problemas = c.execute("PRAGMA foreign_key_check").fetchall()
            if problemas:
                raise sqlite3.IntegrityError(f"La migración dejó referencias rotas: {problemas[:5]}")
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            log.exception("✖ La migración falló; la base quedó como estaba (respaldo en %s)", respaldo.name)
            raise
        finally:
            c.execute("PRAGMA foreign_keys = ON")
            c.close()
        log.warning("✔ Migración completada")

    def _migrar_desde_v2(self) -> None:
        """Pasa una base con nombres wifi_* / adm_* al estándar corporativo TB_CH_PR_CHBD001_*.
        Las columnas son las mismas: solo cambian los nombres de tablas, restricciones e índices."""
        pares = [("wifi_visitante", "VISITANTE"), ("wifi_punto_acceso", "PUNTO_ACCESO"),
                 ("wifi_dispositivo", "DISPOSITIVO"), ("wifi_visita", "VISITA"),
                 ("wifi_consentimiento", "CONSENTIMIENTO"), ("adm_usuario", "USUARIO"),
                 ("adm_sesion", "SESION"), ("adm_auditoria", "AUDITORIA")]
        respaldo = self._respaldar("v2")
        log.warning("⚙ Migrando la base de datos al estándar CHBD001 (respaldo: %s)", respaldo.name)
        c = sqlite3.connect(self.ruta, isolation_level=None)
        try:
            c.execute("PRAGMA foreign_keys = OFF")
            c.execute("BEGIN")
            for sentencia in _sentencias(ESQUEMA.read_text(encoding="utf-8")):
                if "VIEW" not in sentencia.upper() and not sentencia.upper().startswith("PRAGMA"):
                    c.execute(sentencia)
            for viejo, nombre in pares:
                if not c.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (viejo,)).fetchone():
                    continue
                nuevo = f"TB_CH_PR_CHBD001_{nombre}"
                columnas = ", ".join(f[1] for f in c.execute(f"PRAGMA table_info({nuevo})"))
                c.execute(f"INSERT INTO {nuevo} ({columnas}) SELECT {columnas} FROM {viejo}")
            c.execute("DROP VIEW IF EXISTS vw_registro_visita")
            for viejo, _ in reversed(pares):  # primero las tablas que dependen de otras
                c.execute(f"DROP TABLE IF EXISTS {viejo}")
            problemas = c.execute("PRAGMA foreign_key_check").fetchall()
            if problemas:
                raise sqlite3.IntegrityError(f"La migración dejó referencias rotas: {problemas[:5]}")
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            log.exception("✖ La migración falló; la base quedó como estaba (respaldo en %s)", respaldo.name)
            raise
        finally:
            c.execute("PRAGMA foreign_keys = ON")
            c.close()
        log.warning("✔ Migración CHBD001 completada")

    def _respaldar(self, version: str) -> Path:
        respaldo = self.ruta.with_name(f"{self.ruta.stem}.respaldo-{version}-{datetime.now():%Y%m%d-%H%M%S}.db")
        with sqlite3.connect(self.ruta) as origen, sqlite3.connect(respaldo) as copia:
            origen.backup(copia)
        return respaldo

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


def _sentencias(sql: str) -> list[str]:
    """Separa un script SQL en sentencias, ignorando los comentarios '--' (pueden contener ';')."""
    limpio = "\n".join(linea.split("--", 1)[0] for linea in sql.splitlines())
    return [s.strip() for s in limpio.split(";") if s.strip()]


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
