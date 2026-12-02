"""Backend administrativo: login, sesiones y API del panel ejecutivo (/admin)."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

log = logging.getLogger("portal.admin")

WEB = Path(__file__).resolve().parent.parent / "web" / "panel-admin"
COOKIE = "castillo_admin"
DURACION_SESION = timedelta(hours=12)
ITERACIONES = 600_000
LIMA = timezone(timedelta(hours=-5))
FECHA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CODIGO_RE = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
# Solo estas dos áreas ingresan al panel
AREAS = {
    "soporte": "Soporte, Redes y Telecomunicaciones",  # acceso total: usuarios, antenas, auditoría
    "comercial": "Área Comercial",                      # métricas, clientes y Excel (solo lectura)
}
CLAVE_MIN = 10
F_VISITA = "date(v.inicio_en, '-5 hours') BETWEEN ? AND ?"  # filtro por fecha en hora de Lima
J_ANTENA = "TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id"  # visitas con su antena

CABECERAS_SEGURIDAD = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


# ---------------------------------------------------------------- contraseñas
def hash_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, ITERACIONES)
    return f"pbkdf2_sha256${ITERACIONES}${sal.hex()}${dk.hex()}"


def verificar_clave(clave: str, guardado: str) -> bool:
    try:
        _, it, sal, h = guardado.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), int(it))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk.hex(), h)


_HASH_FALSO = hash_clave(secrets.token_hex(8))  # iguala el tiempo de respuesta si el usuario no existe


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Bloqueo:
    """Frena la fuerza bruta: máx. 5 intentos fallidos por IP o usuario cada 15 minutos."""

    def __init__(self, maximo: int = 5, ventana: float = 900):
        self.maximo, self.ventana = maximo, ventana
        self.fallos: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def _limpiar(self, clave: str) -> deque:
        q, ahora = self.fallos[clave], time.monotonic()
        while q and ahora - q[0] > self.ventana:
            q.popleft()
        return q

    def bloqueado(self, *claves: str) -> int:
        """Segundos que faltan para desbloquear (0 = libre)."""
        with self.lock:
            espera = 0
            for c in claves:
                q = self._limpiar(c)
                if len(q) >= self.maximo:
                    espera = max(espera, int(self.ventana - (time.monotonic() - q[0])) + 1)
            return espera

    def fallo(self, *claves: str) -> None:
        with self.lock:
            for c in claves:
                self._limpiar(c).append(time.monotonic())

    def exito(self, *claves: str) -> None:
        with self.lock:
            for c in claves:
                self.fallos.pop(c, None)


# ---------------------------------------------------------------- fechas
def _rango(qs: dict) -> tuple[str, str]:
    hoy = datetime.now(LIMA).date()
    hasta = qs.get("hasta", [""])[0]
    desde = qs.get("desde", [""])[0]
    h = date.fromisoformat(hasta) if FECHA_RE.match(hasta) else hoy
    d = date.fromisoformat(desde) if FECHA_RE.match(desde) else h - timedelta(days=29)
    if d > h:
        d, h = h, d
    if (h - d).days > 1100:
        d = h - timedelta(days=1100)
    return d.isoformat(), h.isoformat()


def _sistema(ua: str | None) -> str:
    ua = (ua or "").lower()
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


# ---------------------------------------------------------------- servicio
class Admin:
    def __init__(self, bd, cfg):
        self.bd, self.cfg = bd, cfg
        self.bloqueo = Bloqueo()

    # ---------- usuarios ----------
    def crear_o_actualizar(self, usuario: str, clave: str, nombre: str = "", rol: str = "soporte") -> None:
        """Usado por el arranque y por `python -m servidor crear-admin` (siempre deja la cuenta activa)."""
        with self.bd.conexion() as c:
            c.execute(
                """INSERT INTO TB_CH_PR_CHBD001_USUARIO (codigo, nombre, clave_hash, rol) VALUES (?, ?, ?, ?)
                   ON CONFLICT (codigo) DO UPDATE SET clave_hash = excluded.clave_hash, rol = excluded.rol,
                       nombre = CASE WHEN excluded.nombre <> '' THEN excluded.nombre ELSE TB_CH_PR_CHBD001_USUARIO.nombre END,
                       es_activo = 1, debe_cambiar_clave = 0""",
                (usuario.strip(), nombre.strip() or usuario.strip().capitalize(), hash_clave(clave), rol),
            )

    # ---------- auditoría ----------
    def auditar(self, accion: str, detalle: str = "", ip: str = "", usuario=None, codigo: str = "") -> None:
        with self.bd.conexion() as c:
            c.execute("INSERT INTO TB_CH_PR_CHBD001_AUDITORIA (usuario_id, codigo_usuario, accion, detalle, ip) VALUES (?, ?, ?, ?, ?)",
                      (usuario["id"] if usuario else None, (usuario["usuario"] if usuario else codigo)[:60],
                       accion, detalle[:300], ip))

    def auditoria(self, limite: int = 60) -> list[dict]:
        with self.bd.conexion() as c:
            return [dict(f) for f in c.execute(
                "SELECT registrado_en AS fecha, codigo_usuario AS usuario, accion, detalle, ip "
                "FROM TB_CH_PR_CHBD001_AUDITORIA ORDER BY id DESC LIMIT ?", (limite,))]

    # ---------- gestión de colaboradores ----------
    def listar_usuarios(self) -> list[dict]:
        with self.bd.conexion() as c:
            return [dict(f) for f in c.execute(
                """SELECT id, codigo AS usuario, nombre, rol, es_activo AS activo, debe_cambiar_clave AS debe_cambiar,
                          creado_en, ultimo_acceso_en AS ultimo_acceso
                   FROM TB_CH_PR_CHBD001_USUARIO ORDER BY es_activo DESC, rol, nombre COLLATE NOCASE""")]

    @staticmethod
    def _validar_clave(clave: str, codigo: str) -> str | None:
        if len(clave) < CLAVE_MIN:
            return f"La contraseña debe tener al menos {CLAVE_MIN} caracteres."
        if clave.lower() == codigo.lower():
            return "La contraseña no puede ser igual al código de colaborador."
        if not (re.search(r"[A-Za-z]", clave) and re.search(r"\d", clave)):
            return "La contraseña debe combinar letras y números."
        return None

    def crear_usuario(self, quien, codigo: str, nombre: str, rol: str, clave: str, ip: str) -> str | None:
        codigo, nombre = codigo.strip().upper(), " ".join(nombre.split())[:60]
        if not CODIGO_RE.match(codigo):
            return "El código de colaborador debe tener de 3 a 30 letras o números (ej. CH0347)."
        if len(nombre) < 3:
            return "Escribe el nombre completo del colaborador."
        if rol not in AREAS:
            return "Elige el área del colaborador."
        error = self._validar_clave(clave, codigo)
        if error:
            return error
        with self.bd.conexion() as c:
            if c.execute("SELECT 1 FROM TB_CH_PR_CHBD001_USUARIO WHERE codigo = ?", (codigo,)).fetchone():
                return f"Ya existe una cuenta con el código {codigo}."
            c.execute("INSERT INTO TB_CH_PR_CHBD001_USUARIO (codigo, nombre, clave_hash, rol, debe_cambiar_clave) VALUES (?, ?, ?, ?, 1)",
                      (codigo, nombre, hash_clave(clave), rol))
        self.auditar("usuario_creado", f"{codigo} · {nombre} · {AREAS[rol]}", ip, quien)
        return None

    def actualizar_usuario(self, quien, uid: int, datos: dict, ip: str) -> str | None:
        with self.bd.conexion() as c:
            u = c.execute("SELECT id, codigo AS usuario, rol, es_activo AS activo FROM TB_CH_PR_CHBD001_USUARIO WHERE id = ?", (uid,)).fetchone()
            if not u:
                return "La cuenta no existe."
            cambios, detalle, cerrar_sesiones = {}, [], False
            if "nombre" in datos:
                nombre = " ".join(str(datos["nombre"]).split())[:60]
                if len(nombre) < 3:
                    return "Escribe el nombre completo del colaborador."
                cambios["nombre"] = nombre
                detalle.append(f"nombre → {nombre}")
            if "rol" in datos and datos["rol"] != u["rol"]:
                if datos["rol"] not in AREAS:
                    return "Área no válida."
                if uid == quien["id"]:
                    return "No puedes cambiar tu propia área."
                cambios["rol"] = datos["rol"]
                detalle.append(f"área → {AREAS[datos['rol']]}")
            if "activo" in datos and bool(datos["activo"]) != bool(u["activo"]):
                if uid == quien["id"]:
                    return "No puedes desactivar tu propia cuenta."
                cambios["es_activo"] = 1 if datos["activo"] else 0
                cerrar_sesiones = not datos["activo"]
                detalle.append("cuenta activada" if datos["activo"] else "cuenta desactivada")
            if datos.get("clave"):
                error = self._validar_clave(str(datos["clave"]), u["usuario"])
                if error:
                    return error
                cambios.update(clave_hash=hash_clave(str(datos["clave"])), debe_cambiar_clave=1)
                cerrar_sesiones = True
                detalle.append("contraseña restablecida (temporal)")
            if not cambios:
                return None
            # Nunca dejar el panel sin al menos una cuenta activa de Soporte
            queda_soporte = c.execute(
                "SELECT COUNT(*) FROM TB_CH_PR_CHBD001_USUARIO WHERE rol = 'soporte' AND es_activo = 1 AND id <> ?", (uid,)).fetchone()[0]
            sera_soporte = cambios.get("rol", u["rol"]) == "soporte" and cambios.get("es_activo", u["activo"]) == 1
            if not queda_soporte and not sera_soporte:
                return "Debe quedar al menos una cuenta activa de Soporte, Redes y Telecomunicaciones."
            c.execute(f"UPDATE TB_CH_PR_CHBD001_USUARIO SET {', '.join(k + ' = ?' for k in cambios)} WHERE id = ?", [*cambios.values(), uid])
            if cerrar_sesiones:
                c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE usuario_id = ?", (uid,))
        self.auditar("usuario_modificado", f"{u['usuario']}: " + ", ".join(detalle), ip, quien)
        return None

    def cambiar_mi_clave(self, quien, actual: str, nueva: str, ip: str, token: str) -> str | None:
        with self.bd.conexion() as c:
            fila = c.execute("SELECT clave_hash FROM TB_CH_PR_CHBD001_USUARIO WHERE id = ?", (quien["id"],)).fetchone()
        if not fila or not verificar_clave(actual, fila["clave_hash"]):
            return "La contraseña actual no es correcta."
        if actual == nueva:
            return "La nueva contraseña debe ser distinta de la actual."
        error = self._validar_clave(nueva, quien["usuario"])
        if error:
            return error
        with self.bd.conexion() as c:
            c.execute("UPDATE TB_CH_PR_CHBD001_USUARIO SET clave_hash = ?, debe_cambiar_clave = 0 WHERE id = ?", (hash_clave(nueva), quien["id"]))
            # cierra las demás sesiones abiertas de esta persona (otros equipos)
            c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE usuario_id = ? AND token_hash <> ?", (quien["id"], _sha(token)))
        self.auditar("clave_cambiada", "cambió su propia contraseña", ip, quien)
        return None

    def asegurar_admin_inicial(self) -> None:
        with self.bd.conexion() as c:
            hay = c.execute("SELECT COUNT(*) FROM TB_CH_PR_CHBD001_USUARIO").fetchone()[0]
        if hay:
            return
        if self.cfg.admin_clave:
            self.crear_o_actualizar(self.cfg.admin_usuario, self.cfg.admin_clave, "Administrador")
            log.info('✔ Administrador inicial "%s" creado desde ADMIN_USER / ADMIN_PASS', self.cfg.admin_usuario)
        else:
            log.warning("⚠ No hay administradores. Crea uno con:  python -m servidor crear-admin <código>")

    # ---------- sesiones ----------
    def iniciar_sesion(self, usuario: str, clave: str, ip: str, ua: str) -> tuple[str | None, str]:
        claves_bloqueo = (f"ip:{ip}", f"u:{usuario.lower()}")
        espera = self.bloqueo.bloqueado(*claves_bloqueo)
        if espera:
            return None, f"Demasiados intentos. Vuelve a intentarlo en {max(1, espera // 60)} min."
        with self.bd.conexion() as c:
            fila = c.execute("SELECT id, codigo AS usuario, clave_hash, es_activo AS activo FROM TB_CH_PR_CHBD001_USUARIO WHERE codigo = ?",
                             (usuario,)).fetchone()
        ok = verificar_clave(clave, fila["clave_hash"] if fila else _HASH_FALSO) and bool(fila) and fila["activo"] == 1
        if not ok:
            self.bloqueo.fallo(*claves_bloqueo)
            log.warning("✖ Login fallido para '%s' desde %s", usuario[:40], ip)
            motivo = "cuenta desactivada" if fila and fila["activo"] == 0 else "código o contraseña incorrectos"
            self.auditar("login_fallido", motivo, ip, codigo=usuario.upper())
            return None, "Usuario o contraseña incorrectos."
        self.bloqueo.exito(*claves_bloqueo)
        token = secrets.token_urlsafe(32)
        ahora = _ahora()
        with self.bd.conexion() as c:
            c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE expira_en < ?", (_iso(ahora),))
            c.execute("INSERT INTO TB_CH_PR_CHBD001_SESION (token_hash, usuario_id, ip, user_agent, expira_en) VALUES (?, ?, ?, ?, ?)",
                      (_sha(token), fila["id"], ip, ua[:300], _iso(ahora + DURACION_SESION)))
            c.execute("UPDATE TB_CH_PR_CHBD001_USUARIO SET ultimo_acceso_en = ? WHERE id = ?", (_iso(ahora), fila["id"]))
        log.info("✔ Ingreso al panel: %s desde %s", usuario, ip)
        self.auditar("login_ok", "ingresó al panel", ip, fila)
        return token, ""

    def usuario_de(self, token: str | None):
        if not token:
            return None
        with self.bd.conexion() as c:
            return c.execute(
                """SELECT u.id, u.codigo AS usuario, u.nombre, u.rol, u.debe_cambiar_clave AS debe_cambiar,
                          u.ultimo_acceso_en AS ultimo_acceso
                   FROM TB_CH_PR_CHBD001_SESION s JOIN TB_CH_PR_CHBD001_USUARIO u ON u.id = s.usuario_id
                   WHERE s.token_hash = ? AND s.expira_en > ? AND u.es_activo = 1""",
                (_sha(token), _iso(_ahora())),
            ).fetchone()

    def cerrar_sesion(self, token: str | None) -> None:
        if token:
            with self.bd.conexion() as c:
                c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE token_hash = ?", (_sha(token),))

    # ---------- métricas ----------
    def _kpis(self, c, d: str, h: str) -> dict:
        r = c.execute(f"""SELECT COUNT(*) AS visitas, COUNT(DISTINCT visitante_id) AS unicos,
                                 COALESCE(SUM(estado IN ('autorizado', 'demo')), 0) AS ok,
                                 COALESCE(SUM(estado = 'error'), 0) AS errores,
                                 COUNT(DISTINCT CASE WHEN procedencia_tipo = 'pais' THEN visitante_id END) AS extranjeros,
                                 COALESCE(SUM(minutos_otorgados), 0) AS minutos
                          FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA}""", (d, h)).fetchone()
        nuevos = c.execute("SELECT COUNT(*) FROM TB_CH_PR_CHBD001_VISITANTE WHERE date(creado_en, '-5 hours') BETWEEN ? AND ?", (d, h)).fetchone()[0]
        promos = c.execute(f"""SELECT COUNT(DISTINCT p.id) FROM TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                               WHERE {F_VISITA} AND p.acepta_promociones = 1""", (d, h)).fetchone()[0]
        unicos = r["unicos"]
        return {
            "visitas": r["visitas"], "visitantes": unicos, "nuevos": nuevos,
            "recurrentes": max(unicos - nuevos, 0), "promociones": promos,
            "extranjeros": r["extranjeros"], "autorizadas": r["ok"], "errores": r["errores"],
            "horasWifi": round(r["minutos"] / 60),
        }

    def dashboard(self, d: str, h: str) -> dict:
        d0, h0 = date.fromisoformat(d), date.fromisoformat(h)
        dias = (h0 - d0).days + 1
        pd, ph = (d0 - timedelta(days=dias)).isoformat(), (d0 - timedelta(days=1)).isoformat()
        with self.bd.conexion() as c:
            kpi, previo = self._kpis(c, d, h), self._kpis(c, pd, ph)

            por_dia = {f["dia"]: f for f in c.execute(f"""
                SELECT date(v.inicio_en, '-5 hours') AS dia, COUNT(*) AS visitas, COUNT(DISTINCT visitante_id) AS visitantes
                FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY dia""", (d, h))}
            nuevos_dia = {f[0]: f[1] for f in c.execute(
                "SELECT date(creado_en, '-5 hours'), COUNT(*) FROM TB_CH_PR_CHBD001_VISITANTE WHERE date(creado_en, '-5 hours') BETWEEN ? AND ? GROUP BY 1", (d, h))}
            serie = []
            for i in range(dias):
                dia = (d0 + timedelta(days=i)).isoformat()
                f = por_dia.get(dia)
                serie.append({"dia": dia, "visitas": f["visitas"] if f else 0,
                              "visitantes": f["visitantes"] if f else 0, "nuevos": nuevos_dia.get(dia, 0)})

            horas = [0] * 24
            for f in c.execute(f"SELECT CAST(strftime('%H', v.inicio_en, '-5 hours') AS INTEGER), COUNT(*) FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY 1", (d, h)):
                horas[f[0]] = f[1]
            semana = [0] * 7  # 0 = domingo
            for f in c.execute(f"SELECT CAST(strftime('%w', v.inicio_en, '-5 hours') AS INTEGER), COUNT(*) FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY 1", (d, h)):
                semana[f[0]] = f[1]

            tipos = {f[0]: f[1] for f in c.execute(
                f"SELECT procedencia_tipo, COUNT(DISTINCT visitante_id) FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY 1", (d, h))}
            top = [dict(f) for f in c.execute(f"""
                SELECT procedencia AS nombre, procedencia_tipo AS tipo, COUNT(*) AS visitas
                FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} GROUP BY procedencia, procedencia_tipo ORDER BY visitas DESC LIMIT 10""", (d, h))]
            aps = [dict(f) for f in c.execute(f"""
                SELECT COALESCE(pa.nombre, pa.mac, 'Sin antena') AS nombre, COUNT(*) AS visitas
                FROM TB_CH_PR_CHBD001_VISITA v LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id
                WHERE {F_VISITA} GROUP BY 1 ORDER BY visitas DESC LIMIT 8""", (d, h))]
            docs = {f[0]: f[1] for f in c.execute(f"""
                SELECT p.tipo_documento, COUNT(DISTINCT p.id) FROM TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                WHERE {F_VISITA} GROUP BY 1""", (d, h))}
            sistemas: dict[str, int] = defaultdict(int)
            for f in c.execute(f"SELECT user_agent FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA}", (d, h)):
                sistemas[_sistema(f[0])] += 1
            recientes = [dict(f) for f in c.execute(f"""
                SELECT p.id, p.nombre, p.apellido, v.procedencia, v.procedencia_tipo, v.inicio_en AS inicio, v.estado,
                       COALESCE(ap.nombre, '') AS ap
                FROM TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO ap ON ap.id = v.punto_acceso_id
                ORDER BY v.inicio_en DESC LIMIT 8""")]
        return {
            "rango": {"desde": d, "hasta": h, "dias": dias, "previoDesde": pd, "previoHasta": ph},
            "kpi": kpi, "previo": previo, "serie": serie, "horas": horas, "semana": semana,
            "tipos": {k: tipos.get(k, 0) for k in ("local", "region", "pais")},
            "topProcedencias": top, "puntosAcceso": aps,
            "documentos": {k: docs.get(k, 0) for k in ("DNI", "CE", "PAS")},
            "sistemas": sorted(({"nombre": k, "visitas": v} for k, v in sistemas.items()), key=lambda x: -x["visitas"]),
            "recientes": recientes,
        }

    def clientes(self, qs: dict) -> dict:
        g = lambda k, dflt="": qs.get(k, [dflt])[0].strip()  # noqa: E731
        try:
            pagina = max(int(g("pagina", "1")), 1)
            por_pagina = min(max(int(g("porPagina", "25")), 5), 100)
        except ValueError:
            pagina, por_pagina = 1, 25
        donde, args = [], []
        q = g("q")[:80]
        if q:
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
        if g("recurrentes") == "1":
            donde.append("s.n > 1")
        if FECHA_RE.match(g("desde")) and FECHA_RE.match(g("hasta")):
            donde.append("EXISTS (SELECT 1 FROM TB_CH_PR_CHBD001_VISITA v WHERE v.visitante_id = p.id AND " + F_VISITA + ")")
            args += [g("desde"), g("hasta")]
        orden = {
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
                       v.minutos_otorgados, v.user_agent, ap.mac AS ap_mac, COALESCE(ap.nombre, '') AS ap, d.mac AS mac
                FROM TB_CH_PR_CHBD001_VISITA v LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO ap ON ap.id = v.punto_acceso_id
                LEFT JOIN TB_CH_PR_CHBD001_DISPOSITIVO d ON d.id = v.dispositivo_id
                WHERE v.visitante_id = ? ORDER BY v.inicio_en DESC LIMIT 100""", (cid,))]
            for v in visitas:
                v["sistema"] = _sistema(v.pop("user_agent"))
            dispositivos = [dict(f) for f in c.execute(
                "SELECT mac, primera_conexion_en AS primera_conexion, ultima_conexion_en AS ultima_conexion "
                "FROM TB_CH_PR_CHBD001_DISPOSITIVO WHERE visitante_id = ? ORDER BY ultima_conexion_en DESC", (cid,))]
            consentimientos = [dict(f) for f in c.execute(
                "SELECT tipo, es_aceptado AS aceptado, version_terminos, ip, registrado_en AS fecha "
                "FROM TB_CH_PR_CHBD001_CONSENTIMIENTO WHERE visitante_id = ? ORDER BY registrado_en DESC LIMIT 20", (cid,))]
        return {"cliente": dict(p), "visitas": visitas, "dispositivos": dispositivos, "consentimientos": consentimientos}

    # ---------- antenas (puntos de acceso) ----------
    def antenas(self, d: str, h: str) -> dict:
        d0, h0 = date.fromisoformat(d), date.fromisoformat(h)
        dias = (h0 - d0).days + 1
        pd, ph = (d0 - timedelta(days=dias)).isoformat(), (d0 - timedelta(days=1)).isoformat()
        fechas = [(d0 + timedelta(days=i)).isoformat() for i in range(dias)]
        with self.bd.conexion() as c:
            aps = {f["mac"]: {"mac": f["mac"], "nombre": f["nombre"], "zona": f["zona"], "registrada": f["creado_en"],
                              "visitas": 0, "clientes": 0, "extranjeros": 0, "nuevos": 0, "previo": 0,
                              "horas": [0] * 24, "semana": [0] * 7, "serie": [0] * dias, "ultima": None}
                   for f in c.execute("SELECT mac, nombre, zona, creado_en FROM TB_CH_PR_CHBD001_PUNTO_ACCESO")}

            def ap(mac):
                return aps.setdefault(mac, {"mac": mac, "nombre": None, "zona": None, "registrada": None, "visitas": 0,
                                            "clientes": 0, "extranjeros": 0, "nuevos": 0, "previo": 0, "horas": [0] * 24,
                                            "semana": [0] * 7, "serie": [0] * dias, "ultima": None})

            for f in c.execute(f"""
                SELECT pa.mac AS ap_mac, COUNT(*) AS visitas, COUNT(DISTINCT v.visitante_id) AS clientes,
                       COUNT(DISTINCT CASE WHEN v.procedencia_tipo = 'pais' THEN v.visitante_id END) AS extranjeros,
                       COUNT(DISTINCT CASE WHEN date(p.creado_en, '-5 hours') BETWEEN ? AND ? THEN p.id END) AS nuevos
                FROM TB_CH_PR_CHBD001_VISITA v JOIN TB_CH_PR_CHBD001_VISITANTE p ON p.id = v.visitante_id
                JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id
                WHERE {F_VISITA} GROUP BY pa.mac""", (d, h, d, h)):
                a = ap(f["ap_mac"])
                a.update(visitas=f["visitas"], clientes=f["clientes"], extranjeros=f["extranjeros"], nuevos=f["nuevos"])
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
            sin_ap = c.execute(f"SELECT COUNT(*) FROM TB_CH_PR_CHBD001_VISITA v WHERE {F_VISITA} AND v.punto_acceso_id IS NULL", (d, h)).fetchone()[0]
        lista = sorted(aps.values(), key=lambda a: (-a["visitas"], a["nombre"] or "~"))
        total = sum(a["visitas"] for a in lista)
        for a in lista:
            a["participacion"] = round(a["visitas"] * 100 / total, 1) if total else 0
            a["horaPico"] = max(range(24), key=lambda i: a["horas"][i]) if a["visitas"] else None
            a["diaPico"] = max(range(7), key=lambda i: a["semana"][i]) if a["visitas"] else None
        return {"rango": {"desde": d, "hasta": h, "dias": dias}, "fechas": fechas, "total": total,
                "sinAntena": sin_ap, "antenas": lista}

    def guardar_antena(self, mac: str, nombre: str, zona: str, quien=None, ip: str = "") -> str | None:
        """Crea o renombra una antena. Devuelve un mensaje de error o None si todo salió bien."""
        mac = mac.strip().lower().replace("-", ":")
        if not re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
            return "La MAC debe tener el formato aa:bb:cc:dd:ee:ff"
        nombre, zona = nombre.strip()[:40], zona.strip()[:40]
        if not nombre:
            return "Ponle un nombre a la antena"
        with self.bd.conexion() as c:
            c.execute("""INSERT INTO TB_CH_PR_CHBD001_PUNTO_ACCESO (mac, nombre, zona) VALUES (?, ?, ?)
                         ON CONFLICT (mac) DO UPDATE SET nombre = excluded.nombre, zona = excluded.zona""",
                      (mac, nombre, zona or None))
        log.info("✔ Antena %s → %s (%s)", mac, nombre, zona or "sin zona")
        self.auditar("antena_guardada", f"{mac} → {nombre} ({zona or 'sin zona'})", ip, quien)
        return None


# ---------------------------------------------------------------- HTTP
def _leer_json(handler, limite: int = 4096) -> dict:
    try:
        largo = int(handler.headers.get("Content-Length", 0))
        if 0 < largo <= limite:
            datos = json.loads(handler.rfile.read(largo).decode("utf-8"))
            return datos if isinstance(datos, dict) else {}
    except (ValueError, UnicodeDecodeError):
        pass
    return {}


def _token(handler) -> str | None:
    for parte in handler.headers.get("Cookie", "").split(";"):
        k, _, v = parte.strip().partition("=")
        if k == COOKIE and v:
            return v
    return None


def _cookie(valor: str, max_age: int) -> str:
    return f"{COOKIE}={valor}; Path=/admin; HttpOnly; SameSite=Strict; Max-Age={max_age}"


def _pagina(handler, nombre: str) -> None:
    html = (WEB / nombre).read_text(encoding="utf-8")
    html = re.sub(r'(src|href)="/admin/static/([^"?]+)"',
                  lambda m: f'{m.group(1)}="/admin/static/{m.group(2)}?v={int((WEB / m.group(2)).stat().st_mtime)}"', html)
    handler._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8", extra=CABECERAS_SEGURIDAD)


def manejar_get(handler, admin: Admin, ruta: str) -> None:
    usuario = admin.usuario_de(_token(handler))
    qs = parse_qs(urlsplit(handler.path).query)

    if ruta.startswith("/admin/static/"):
        nombre = ruta.rsplit("/", 1)[-1]
        archivo = WEB / nombre
        tipos = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}
        if not re.fullmatch(r"[\w.-]+\.(css|js|svg)", nombre) or not archivo.is_file():
            return handler._enviar(404, b"Not found")
        return handler._enviar(200, archivo.read_bytes(), tipos[archivo.suffix], "no-cache")

    if ruta in ("/admin/login", "/admin/login/"):
        if usuario:
            return handler._enviar(302, extra={"Location": "/admin/"})
        return _pagina(handler, "login.html")
    if ruta in ("/admin", "/admin/"):
        if not usuario:
            return handler._enviar(302, extra={"Location": "/admin/login"})
        return _pagina(handler, "panel.html")

    # --- API (requiere sesión) ---
    if not usuario:
        return handler._json(401, {"ok": False, "error": "Sesión expirada. Vuelve a ingresar."})
    if ruta == "/admin/api/yo":
        return handler._json(200, {"ok": True, "usuario": usuario["usuario"], "nombre": usuario["nombre"],
                                   "rol": usuario["rol"], "area": AREAS.get(usuario["rol"], ""),
                                   "debeCambiar": bool(usuario["debe_cambiar"])})
    if usuario["debe_cambiar"]:  # con clave temporal solo puede cambiarla
        return handler._json(403, {"ok": False, "error": "Debes cambiar tu contraseña temporal.", "debeCambiar": True})
    if ruta in ("/admin/api/usuarios", "/admin/api/auditoria"):
        if usuario["rol"] != "soporte":
            return handler._json(403, {"ok": False, "error": "Solo el área de Soporte, Redes y Telecomunicaciones puede ver esta sección."})
        if ruta == "/admin/api/usuarios":
            return handler._json(200, {"usuarios": admin.listar_usuarios(), "areas": AREAS, "yo": usuario["id"]})
        return handler._json(200, {"eventos": admin.auditoria()})
    if ruta == "/admin/api/dashboard":
        return handler._json(200, admin.dashboard(*_rango(qs)))
    if ruta == "/admin/api/clientes":
        return handler._json(200, admin.clientes(qs))
    if ruta == "/admin/api/antenas":
        return handler._json(200, admin.antenas(*_rango(qs)))
    m = re.fullmatch(r"/admin/api/clientes/(\d+)", ruta)
    if m:
        datos = admin.cliente(int(m.group(1)))
        return handler._json(200, datos) if datos else handler._json(404, {"ok": False, "error": "Cliente no encontrado"})
    if ruta == "/admin/exportar.csv":
        d, h = _rango(qs)
        admin.auditar("exportacion", f"Excel de visitas {d} a {h}", handler._ip(), usuario)
        return handler._enviar(200, admin.bd.exportar_csv(d, h), "text/csv; charset=utf-8", extra={
            "Content-Disposition": f'attachment; filename="clientes-wifi-{d}-a-{h}.csv"'})
    handler._json(404, {"ok": False, "error": "No encontrado"})


def manejar_post(handler, admin: Admin, ruta: str) -> None:
    # Protección CSRF: solo JSON con cabecera propia (un formulario de otro sitio no puede enviarla)
    if handler.headers.get("X-Requested-With") != "castillo-admin":
        return handler._json(403, {"ok": False, "error": "Solicitud no permitida."})
    if ruta == "/admin/api/login":
        datos = _leer_json(handler)
        usuario = str(datos.get("usuario", ""))[:60].strip()
        clave = str(datos.get("clave", ""))[:200]
        if not usuario or not clave:
            return handler._json(400, {"ok": False, "error": "Ingresa tu usuario y contraseña."})
        token, error = admin.iniciar_sesion(usuario, clave, handler._ip(), handler.headers.get("User-Agent", ""))
        if not token:
            return handler._json(429 if "intentos" in error else 401, {"ok": False, "error": error})
        return handler._enviar(200, b'{"ok": true}', "application/json; charset=utf-8",
                               extra={"Set-Cookie": _cookie(token, int(DURACION_SESION.total_seconds()))})
    if ruta == "/admin/api/logout":
        admin.cerrar_sesion(_token(handler))
        return handler._enviar(200, b'{"ok": true}', "application/json; charset=utf-8",
                               extra={"Set-Cookie": _cookie("", 0)})
    # --- acciones que requieren sesión ---
    token = _token(handler)
    quien = admin.usuario_de(token)
    if not quien:
        return handler._json(401, {"ok": False, "error": "Sesión expirada. Vuelve a ingresar."})
    ip = handler._ip()
    responder = lambda error: (handler._json(400, {"ok": False, "error": error}) if error  # noqa: E731
                               else handler._json(200, {"ok": True}))

    if ruta == "/admin/api/mi-clave":  # disponible para todos, incluso con clave temporal
        datos = _leer_json(handler)
        return responder(admin.cambiar_mi_clave(quien, str(datos.get("actual", ""))[:200],
                                                str(datos.get("nueva", ""))[:200], ip, token))
    if quien["debe_cambiar"]:
        return handler._json(403, {"ok": False, "error": "Debes cambiar tu contraseña temporal.", "debeCambiar": True})
    if quien["rol"] != "soporte":
        return handler._json(403, {"ok": False, "error": "Solo el área de Soporte, Redes y Telecomunicaciones puede hacer cambios."})

    if ruta == "/admin/api/antenas":
        datos = _leer_json(handler)
        return responder(admin.guardar_antena(str(datos.get("mac", "")), str(datos.get("nombre", "")),
                                              str(datos.get("zona", "")), quien, ip))
    if ruta == "/admin/api/usuarios":
        datos = _leer_json(handler)
        return responder(admin.crear_usuario(quien, str(datos.get("usuario", "")), str(datos.get("nombre", "")),
                                             str(datos.get("rol", "")), str(datos.get("clave", ""))[:200], ip))
    m = re.fullmatch(r"/admin/api/usuarios/(\d+)", ruta)
    if m:
        datos = {k: v for k, v in _leer_json(handler).items() if k in ("nombre", "rol", "activo", "clave")}
        return responder(admin.actualizar_usuario(quien, int(m.group(1)), datos, ip))
    handler._json(404, {"ok": False, "error": "No encontrado"})
