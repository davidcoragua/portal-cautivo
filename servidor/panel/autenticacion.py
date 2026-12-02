# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Ingreso al panel, sesiones y cambio de contraseña (OWASP A2: autenticación)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from ..seguridad import (HASH_DE_RELLENO, LimiteIntentos, error_politica_clave, hash_clave, hash_token,
                         nuevo_token, para_log, verificar_clave)
from .gestion_usuarios import Auditoria

log = logging.getLogger("portal.autenticacion")

DURACION_MAXIMA_SESION = timedelta(hours=12)   # aunque se use sin parar, a las 12 h se vuelve a ingresar
INTENTOS_PERMITIDOS = 5                        # intentos fallidos por IP o por código...
VENTANA_BLOQUEO = 15 * 60                      # ...en 15 minutos


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class Autenticacion:
    def __init__(self, bd, auditoria: Auditoria, minutos_inactividad: int = 30):
        self.bd, self.auditoria = bd, auditoria
        self.inactividad = timedelta(minutes=max(minutos_inactividad, 5))
        self.bloqueo = LimiteIntentos(INTENTOS_PERMITIDOS, VENTANA_BLOQUEO)

    def iniciar_sesion(self, codigo: str, clave: str, ip: str, user_agent: str) -> tuple[str | None, str]:
        """Devuelve (token, "") si el ingreso es correcto, o (None, mensaje de error)."""
        claves_bloqueo = (f"ip:{ip}", f"codigo:{codigo.lower()}")
        espera = self.bloqueo.segundos_de_espera(*claves_bloqueo)
        if espera:
            self.auditoria.registrar("login_bloqueado", "demasiados intentos fallidos", ip, codigo=codigo.upper())
            return None, f"Demasiados intentos. Vuelve a intentarlo en {max(1, espera // 60)} min."
        with self.bd.conexion() as c:
            fila = c.execute("SELECT id, codigo AS usuario, clave_hash, es_activo AS activo FROM TB_CH_PR_CHBD001_USUARIO "
                             "WHERE codigo = ?", (codigo,)).fetchone()
        # Se verifica siempre (con un hash de relleno si no existe) para no revelar qué códigos existen
        ok = verificar_clave(clave, fila["clave_hash"] if fila else HASH_DE_RELLENO) and bool(fila) and fila["activo"] == 1
        if not ok:
            self.bloqueo.registrar(*claves_bloqueo)
            log.warning("✖ Ingreso fallido al panel para '%s' desde %s", para_log(codigo, 40), ip)
            motivo = "cuenta desactivada" if fila and fila["activo"] == 0 else "código o contraseña incorrectos"
            self.auditoria.registrar("login_fallido", motivo, ip, codigo=codigo.upper())
            return None, "Usuario o contraseña incorrectos."  # mismo mensaje en todos los casos
        self.bloqueo.limpiar(*claves_bloqueo)
        token, ahora = nuevo_token(), _ahora()   # token nuevo en cada ingreso: evita la fijación de sesión
        with self.bd.conexion() as c:
            c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE expira_en < ?", (_iso(ahora),))
            c.execute("INSERT INTO TB_CH_PR_CHBD001_SESION (token_hash, usuario_id, ip, user_agent, creado_en, expira_en) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      (hash_token(token), fila["id"], ip, user_agent[:300], _iso(ahora), _iso(ahora + self.inactividad)))
            c.execute("UPDATE TB_CH_PR_CHBD001_USUARIO SET ultimo_acceso_en = ? WHERE id = ?", (_iso(ahora), fila["id"]))
        log.info("✔ Ingreso al panel: %s desde %s", para_log(fila["usuario"]), ip)
        self.auditoria.registrar("login_ok", "ingresó al panel", ip, fila)
        return token, ""

    def usuario_de(self, token: str | None):
        """Usuario dueño de una sesión vigente. Cada uso extiende la sesión por el tiempo de inactividad,
        sin pasar nunca de DURACION_MAXIMA_SESION desde el ingreso."""
        if not token:
            return None
        ahora = _ahora()
        with self.bd.conexion() as c:
            fila = c.execute(
                """SELECT u.id, u.codigo AS usuario, u.nombre, u.rol, u.debe_cambiar_clave AS debe_cambiar,
                          s.creado_en AS sesion_creada
                   FROM TB_CH_PR_CHBD001_SESION s JOIN TB_CH_PR_CHBD001_USUARIO u ON u.id = s.usuario_id
                   WHERE s.token_hash = ? AND s.expira_en > ? AND u.es_activo = 1""",
                (hash_token(token), _iso(ahora))).fetchone()
            if fila:
                creada = datetime.strptime(fila["sesion_creada"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                nueva_expiracion = min(ahora + self.inactividad, creada + DURACION_MAXIMA_SESION)
                c.execute("UPDATE TB_CH_PR_CHBD001_SESION SET expira_en = ? WHERE token_hash = ?",
                          (_iso(nueva_expiracion), hash_token(token)))
        return fila

    def cerrar_sesion(self, token: str | None) -> None:
        if token:
            with self.bd.conexion() as c:
                c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE token_hash = ?", (hash_token(token),))

    def cambiar_mi_clave(self, quien, actual: str, nueva: str, ip: str, token: str) -> str | None:
        with self.bd.conexion() as c:
            fila = c.execute("SELECT clave_hash FROM TB_CH_PR_CHBD001_USUARIO WHERE id = ?", (quien["id"],)).fetchone()
        if not fila or not verificar_clave(actual, fila["clave_hash"]):
            return "La contraseña actual no es correcta."
        if actual == nueva:
            return "La nueva contraseña debe ser distinta de la actual."
        error = error_politica_clave(nueva, quien["usuario"])
        if error:
            return error
        with self.bd.conexion() as c:
            c.execute("UPDATE TB_CH_PR_CHBD001_USUARIO SET clave_hash = ?, debe_cambiar_clave = 0 WHERE id = ?",
                      (hash_clave(nueva), quien["id"]))
            # cierra las demás sesiones abiertas de esta persona (otros equipos)
            c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE usuario_id = ? AND token_hash <> ?",
                      (quien["id"], hash_token(token)))
        self.auditoria.registrar("clave_cambiada", "cambió su propia contraseña", ip, quien)
        return None
