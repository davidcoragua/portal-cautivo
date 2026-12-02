# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Datos del panel: resumen ejecutivo, clientes y antenas WiFi.

Todas las consultas usan parámetros (?) — OWASP A1. Los fragmentos que se arman con f-string (F_VISITA,
J_ANTENA, el ORDER BY) son constantes de este archivo o salen de una lista cerrada, nunca del usuario.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from ..seguridad import para_log
from .gestion_usuarios import Auditoria

log = logging.getLogger("portal.metricas")

LIMA = timezone(timedelta(hours=-5))
FECHA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
F_VISITA = "date(v.inicio_en, '-5 hours') BETWEEN ? AND ?"  # filtro por fecha en hora de Lima
J_ANTENA = "TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id"


def rango_fechas(qs: dict) -> tuple[str, str]:
    """Periodo pedido (?desde=&hasta=), validado. Por defecto, los últimos 30 días."""
    hoy = datetime.now(LIMA).date()
    hasta, desde = qs.get("hasta", [""])[0], qs.get("desde", [""])[0]
    h = date.fromisoformat(hasta) if FECHA_RE.match(hasta) else hoy
    d = date.fromisoformat(desde) if FECHA_RE.match(desde) else h - timedelta(days=29)
    if d > h:
        d, h = h, d
    if (h - d).days > 1100:
        d = h - timedelta(days=1100)
    return d.isoformat(), h.isoformat()


def sistema_operativo(user_agent: str | None) -> str:
    ua = (user_agent or "").lower()
    if "iphone" in ua or "ipad" in ua:
        return "iPhone / iPad"
    if "android" in ua:
        return "Android"
    if "windows" in ua:
        return "Windows"
    if "mac os" in ua or "macintosh" in ua:
        return "Mac"
    if "linux" in ua or "cros" in ua:
        return "ChromeOS"
    return "Otro"


class Metricas:
    def __init__(self, bd, auditoria: Auditoria):
        self.bd, self.auditoria = bd, auditoria

    # ---------------------------------------------------------------- resumen ejecutivo
    def _indicadores(self, c, d: str, h: str) -> dict:
        r = c.execute(f"""SELECT COUNT(*) AS visitas, COUNT(DISTINCT visitante_id) AS unicos,
                                 COUNT(DISTINCT CASE WHEN procedencia_tipo = 'pais' THEN visitante_id END) AS extranjeros
                          FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA}""", (d, h)).fetchone()
        nuevos = c.execute("SELECT COUNT(*) FROM TB_CH_PR_CHBD001_VISITANTE WHERE date(creado_en, '-5 hours') BETWEEN ? AND ?",
                           (d, h)).fetchone()[0]
        promos = c.execute(f"""SELECT COUNT(DISTINCT p.id) FROM TB_CH_PR_CHBD001_VISITA v
                               JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                               WHERE {F_VISITA} AND p.acepta_promociones = 1""", (d, h)).fetchone()[0]
        unicos = r["unicos"]
        return {"visitas": r["visitas"], "visitantes": unicos, "nuevos": nuevos,
                "recurrentes": max(unicos - nuevos, 0), "promociones": promos, "extranjeros": r["extranjeros"]}

    def resumen(self, d: str, h: str) -> dict:
        d0, h0 = date.fromisoformat(d), date.fromisoformat(h)
        dias = (h0 - d0).days + 1
        pd, ph = (d0 - timedelta(days=dias)).isoformat(), (d0 - timedelta(days=1)).isoformat()
        with self.bd.conexion() as c:
            kpi, previo = self._indicadores(c, d, h), self._indicadores(c, pd, ph)

            por_dia = {f["dia"]: f for f in c.execute(f"""
                SELECT date(v.inicio_en, '-5 hours') AS dia, COUNT(*) AS visitas, COUNT(DISTINCT visitante_id) AS visitantes
                FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY dia""", (d, h))}
            nuevos_dia = {f[0]: f[1] for f in c.execute(
                "SELECT date(creado_en, '-5 hours'), COUNT(*) FROM TB_CH_PR_CHBD001_VISITANTE "
                "WHERE date(creado_en, '-5 hours') BETWEEN ? AND ? GROUP BY 1", (d, h))}
            serie = []
            for i in range(dias):
                dia = (d0 + timedelta(days=i)).isoformat()
                f = por_dia.get(dia)
                serie.append({"dia": dia, "visitas": f["visitas"] if f else 0,
                              "visitantes": f["visitantes"] if f else 0, "nuevos": nuevos_dia.get(dia, 0)})

            horas = [0] * 24
            for f in c.execute(f"SELECT CAST(strftime('%H', v.inicio_en, '-5 hours') AS INTEGER), COUNT(*) "
                               f"FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY 1", (d, h)):
                horas[f[0]] = f[1]
            semana = [0] * 7  # 0 = domingo
            for f in c.execute(f"SELECT CAST(strftime('%w', v.inicio_en, '-5 hours') AS INTEGER), COUNT(*) "
                               f"FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY 1", (d, h)):
                semana[f[0]] = f[1]

            tipos = {f[0]: f[1] for f in c.execute(
                f"SELECT procedencia_tipo, COUNT(DISTINCT visitante_id) FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY 1",
                (d, h))}
            top = [dict(f) for f in c.execute(f"""
                SELECT procedencia AS nombre, procedencia_tipo AS tipo, COUNT(*) AS visitas
                FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA}
                GROUP BY procedencia, procedencia_tipo ORDER BY visitas DESC LIMIT 10""", (d, h))]
            antenas = [dict(f) for f in c.execute(f"""
                SELECT COALESCE(pa.nombre, pa.mac, 'Sin antena') AS nombre, COUNT(*) AS visitas
                FROM TB_CH_PR_CHBD001_VISITA v LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id
                WHERE {F_VISITA} GROUP BY 1 ORDER BY visitas DESC LIMIT 8""", (d, h))]
            docs = {f[0]: f[1] for f in c.execute(f"""
                SELECT p.tipo_documento, COUNT(DISTINCT p.id) FROM TB_CH_PR_CHBD001_VISITA v
                JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id WHERE {F_VISITA} GROUP BY 1""", (d, h))}
            sistemas: dict[str, int] = defaultdict(int)
            for f in c.execute(f"SELECT user_agent FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA}", (d, h)):
                sistemas[sistema_operativo(f[0])] += 1
            recientes = [dict(f) for f in c.execute("""
                SELECT p.id, p.nombre, p.apellido, v.procedencia, v.procedencia_tipo, v.inicio_en AS inicio, v.estado,
                       COALESCE(pa.nombre, '') AS ap
                FROM TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id
                ORDER BY v.inicio_en DESC LIMIT 8""")]
        return {
            "rango": {"desde": d, "hasta": h, "dias": dias, "previoDesde": pd, "previoHasta": ph},
            "kpi": kpi, "previo": previo, "serie": serie, "horas": horas, "semana": semana,
            "tipos": {k: tipos.get(k, 0) for k in ("local", "region", "pais")},
            "topProcedencias": top, "puntosAcceso": antenas,
            "documentos": {k: docs.get(k, 0) for k in ("DNI", "CE", "PAS")},
            "sistemas": sorted(({"nombre": k, "visitas": v} for k, v in sistemas.items()), key=lambda x: -x["visitas"]),
            "recientes": recientes,
        }

    # ---------------------------------------------------------------- clientes
    def clientes(self, qs: dict) -> dict:
        g = lambda k, dflt="": qs.get(k, [dflt])[0].strip()  # noqa: E731
        try:
            pagina = max(int(g("pagina", "1")), 1)
            por_pagina = min(max(int(g("porPagina", "25")), 5), 100)
        except ValueError:
            pagina, por_pagina = 1, 25
        donde, args = [], []
        q = g("q")[:80]
        if q:  # el texto se escapa para LIKE y viaja como parámetro
            patron = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            donde.append("""(p.nombre || ' ' || p.apellido LIKE ? ESCAPE '\\' OR p.numero_documento LIKE ? ESCAPE '\\'
                             OR p.correo LIKE ? ESCAPE '\\' OR p.celular LIKE ? ESCAPE '\\')""")
            args += [patron] * 4
        if g("tipo") in ("local", "region", "pais"):
            donde.append("EXISTS (SELECT 1 FROM TB_CH_PR_CHBD001_VISITA x WHERE x.visitante_id = p.id AND x.procedencia_tipo = ?)")
            args.append(g("tipo"))
        if g("promos") in ("0", "1"):
            donde.append("p.acepta_promociones = ?")
            args.append(int(g("promos")))
        if FECHA_RE.match(g("desde")) and FECHA_RE.match(g("hasta")):
            donde.append("EXISTS (SELECT 1 FROM TB_CH_PR_CHBD001_VISITA v WHERE v.visitante_id = p.id AND " + F_VISITA + ")")
            args += [g("desde"), g("hasta")]
        orden = {  # lista cerrada: el usuario solo elige una clave
            "reciente": "s.ultima DESC", "visitas": "s.n DESC, s.ultima DESC",
            "nombre": "p.nombre COLLATE NOCASE, p.apellido COLLATE NOCASE", "antiguos": "s.primera ASC",
        }.get(g("orden"), "s.ultima DESC")
        base = """FROM TB_CH_PR_CHBD001_VISITANTE p
                  JOIN (SELECT visitante_id, COUNT(*) AS n, MAX(inicio_en) AS ultima, MIN(inicio_en) AS primera
                        FROM TB_CH_PR_CHBD001_VISITA GROUP BY visitante_id) s ON s.visitante_id = p.id"""
        where = (" WHERE " + " AND ".join(donde)) if donde else ""
        with self.bd.conexion() as c:
            total = c.execute(f"SELECT COUNT(*) {base}{where}", args).fetchone()[0]
            filas = [dict(f) for f in c.execute(f"""
                SELECT p.id, p.nombre, p.apellido, p.tipo_documento, p.numero_documento, p.correo, p.celular,
                       p.acepta_promociones, s.n AS visitas, s.ultima, s.primera,
                       (SELECT procedencia FROM TB_CH_PR_CHBD001_VISITA WHERE visitante_id = p.id ORDER BY inicio_en DESC LIMIT 1) AS procedencia,
                       (SELECT procedencia_tipo FROM TB_CH_PR_CHBD001_VISITA WHERE visitante_id = p.id ORDER BY inicio_en DESC LIMIT 1) AS procedencia_tipo
                {base}{where} ORDER BY {orden} LIMIT ? OFFSET ?""", [*args, por_pagina, (pagina - 1) * por_pagina])]
        return {"total": total, "pagina": pagina, "porPagina": por_pagina, "clientes": filas}

    def cliente(self, cid: int) -> dict | None:
        with self.bd.conexion() as c:
            p = c.execute("SELECT * FROM TB_CH_PR_CHBD001_VISITANTE WHERE id = ?", (cid,)).fetchone()
            if not p:
                return None
            visitas = [dict(f) for f in c.execute("""
                SELECT v.id, v.inicio_en AS inicio, v.expira_en, v.estado, v.procedencia, v.procedencia_tipo, v.ssid, v.ip,
                       v.minutos_otorgados, v.user_agent, pa.mac AS ap_mac, COALESCE(pa.nombre, '') AS ap, d.mac AS mac
                FROM TB_CH_PR_CHBD001_VISITA v LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id
                LEFT JOIN TB_CH_PR_CHBD001_DISPOSITIVO d ON d.id = v.dispositivo_id
                WHERE v.visitante_id = ? ORDER BY v.inicio_en DESC LIMIT 100""", (cid,))]
            for v in visitas:
                v["sistema"] = sistema_operativo(v.pop("user_agent"))
            dispositivos = [dict(f) for f in c.execute(
                "SELECT mac, primera_conexion_en AS primera_conexion, ultima_conexion_en AS ultima_conexion "
                "FROM TB_CH_PR_CHBD001_DISPOSITIVO WHERE visitante_id = ? ORDER BY ultima_conexion_en DESC", (cid,))]
            consentimientos = [dict(f) for f in c.execute(
                "SELECT tipo, es_aceptado AS aceptado, version_terminos, ip, registrado_en AS fecha "
                "FROM TB_CH_PR_CHBD001_CONSENTIMIENTO WHERE visitante_id = ? ORDER BY registrado_en DESC LIMIT 20", (cid,))]
        return {"cliente": dict(p), "visitas": visitas, "dispositivos": dispositivos, "consentimientos": consentimientos}

    # ---------------------------------------------------------------- antenas WiFi
    def antenas(self, d: str, h: str) -> dict:
        d0, h0 = date.fromisoformat(d), date.fromisoformat(h)
        dias = (h0 - d0).days + 1
        pd, ph = (d0 - timedelta(days=dias)).isoformat(), (d0 - timedelta(days=1)).isoformat()
        fechas = [(d0 + timedelta(days=i)).isoformat() for i in range(dias)]

        def vacia(mac, nombre=None, zona=None, registrada=None):
            return {"mac": mac, "nombre": nombre, "zona": zona, "registrada": registrada, "visitas": 0, "clientes": 0,
                    "extranjeros": 0, "nuevos": 0, "previo": 0, "horas": [0] * 24, "semana": [0] * 7,
                    "serie": [0] * dias, "ultima": None}

        with self.bd.conexion() as c:
            aps = {f["mac"]: vacia(f["mac"], f["nombre"], f["zona"], f["creado_en"])
                   for f in c.execute("SELECT mac, nombre, zona, creado_en FROM TB_CH_PR_CHBD001_PUNTO_ACCESO")}
            ap = lambda mac: aps.setdefault(mac, vacia(mac))  # noqa: E731

            for f in c.execute(f"""
                SELECT pa.mac AS mac, COUNT(*) AS visitas, COUNT(DISTINCT v.visitante_id) AS clientes,
                       COUNT(DISTINCT CASE WHEN v.procedencia_tipo = 'pais' THEN v.visitante_id END) AS extranjeros,
                       COUNT(DISTINCT CASE WHEN date(p.creado_en, '-5 hours') BETWEEN ? AND ? THEN p.id END) AS nuevos
                FROM {J_ANTENA} JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                WHERE {F_VISITA} GROUP BY pa.mac""", (d, h, d, h)):
                ap(f["mac"]).update(visitas=f["visitas"], clientes=f["clientes"], extranjeros=f["extranjeros"], nuevos=f["nuevos"])
            for f in c.execute(f"SELECT pa.mac, COUNT(*) FROM {J_ANTENA} WHERE {F_VISITA} GROUP BY 1", (pd, ph)):
                ap(f[0])["previo"] = f[1]
            for f in c.execute(f"SELECT pa.mac, MAX(v.inicio_en) FROM {J_ANTENA} GROUP BY 1"):
                ap(f[0])["ultima"] = f[1]
            for f in c.execute(f"""SELECT pa.mac, CAST(strftime('%H', v.inicio_en, '-5 hours') AS INTEGER), COUNT(*)
                                   FROM {J_ANTENA} WHERE {F_VISITA} GROUP BY 1, 2""", (d, h)):
                ap(f[0])["horas"][f[1]] = f[2]
            for f in c.execute(f"""SELECT pa.mac, CAST(strftime('%w', v.inicio_en, '-5 hours') AS INTEGER), COUNT(*)
                                   FROM {J_ANTENA} WHERE {F_VISITA} GROUP BY 1, 2""", (d, h)):
                ap(f[0])["semana"][f[1]] = f[2]
            indice = {dia: i for i, dia in enumerate(fechas)}
            for f in c.execute(f"""SELECT pa.mac, date(v.inicio_en, '-5 hours'), COUNT(*)
                                   FROM {J_ANTENA} WHERE {F_VISITA} GROUP BY 1, 2""", (d, h)):
                if f[1] in indice:
                    ap(f[0])["serie"][indice[f[1]]] = f[2]
        lista = sorted(aps.values(), key=lambda a: (-a["visitas"], a["nombre"] or "~"))
        total = sum(a["visitas"] for a in lista)
        for a in lista:
            a["participacion"] = round(a["visitas"] * 100 / total, 1) if total else 0
            a["horaPico"] = max(range(24), key=lambda i: a["horas"][i]) if a["visitas"] else None
            a["diaPico"] = max(range(7), key=lambda i: a["semana"][i]) if a["visitas"] else None
        return {"rango": {"desde": d, "hasta": h, "dias": dias}, "fechas": fechas, "total": total, "antenas": lista}

    def guardar_antena(self, mac: str, nombre: str, zona: str, quien, ip: str) -> str | None:
        """Crea o renombra una antena. Devuelve un mensaje de error o None si todo salió bien."""
        mac = mac.strip().lower().replace("-", ":")
        if not MAC_RE.match(mac):
            return "La MAC debe tener el formato aa:bb:cc:dd:ee:ff"
        nombre, zona = " ".join(nombre.split())[:40], " ".join(zona.split())[:40]
        if not nombre:
            return "Ponle un nombre a la antena"
        with self.bd.conexion() as c:
            c.execute("""INSERT INTO TB_CH_PR_CHBD001_PUNTO_ACCESO (mac, nombre, zona) VALUES (?, ?, ?)
                         ON CONFLICT (mac) DO UPDATE SET nombre = excluded.nombre, zona = excluded.zona""",
                      (mac, nombre, zona or None))
        log.info("✔ Antena %s → %s", mac, para_log(nombre, 40))
        self.auditoria.registrar("antena_guardada", f"{mac} → {nombre} ({zona or 'sin zona'})", ip, quien)
        return None
