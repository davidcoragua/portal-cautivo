# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Controles de seguridad compartidos (OWASP Top 10).

  · Contraseñas con PBKDF2-SHA256 y política mínima .................. A2 / A3
  · Tokens de sesión aleatorios, guardados solo como hash ............. A2
  · Límite de intentos (fuerza bruta en el panel, abuso del portal) .... A2 / A10
  · Cabeceras HTTP de seguridad (CSP, anti-clickjacking, HSTS) ........ A6 / A7
  · Texto seguro para el log (sin saltos de línea inyectados) ......... A1 / A10
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque

# ---------------------------------------------------------------- contraseñas
ITERACIONES_PBKDF2 = 600_000
LARGO_MINIMO_CLAVE = 10


def hash_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, ITERACIONES_PBKDF2)
    return f"pbkdf2_sha256${ITERACIONES_PBKDF2}${sal.hex()}${dk.hex()}"


def verificar_clave(clave: str, guardado: str) -> bool:
    try:
        _, iteraciones, sal, esperado = guardado.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), int(iteraciones))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk.hex(), esperado)


# Hash de relleno: si el usuario no existe se verifica igual contra este, para que el tiempo de respuesta
# no revele qué códigos de colaborador existen (enumeración de usuarios).
HASH_DE_RELLENO = hash_clave(secrets.token_hex(8))


def error_politica_clave(clave: str, codigo: str) -> str | None:
    """Devuelve el motivo por el que la contraseña no cumple la política, o None si es válida."""
    if len(clave) < LARGO_MINIMO_CLAVE:
        return f"La contraseña debe tener al menos {LARGO_MINIMO_CLAVE} caracteres."
    if clave.lower() == codigo.lower():
        return "La contraseña no puede ser igual al código de colaborador."
    if not (re.search(r"[A-Za-z]", clave) and re.search(r"\d", clave)):
        return "La contraseña debe combinar letras y números."
    return None


# ---------------------------------------------------------------- sesiones
def nuevo_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """En la base solo se guarda el SHA-256 del token: si alguien la copia, no obtiene sesiones válidas."""
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------- límite de intentos
class LimiteIntentos:
    """Cuenta eventos por clave (IP, usuario...) en una ventana de tiempo deslizante."""

    def __init__(self, maximo: int, ventana_segundos: float):
        self.maximo, self.ventana = maximo, ventana_segundos
        self._eventos: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _vigentes(self, clave: str, ahora: float) -> deque:
        q = self._eventos[clave]
        while q and ahora - q[0] > self.ventana:
            q.popleft()
        return q

    def registrar(self, *claves: str) -> None:
        ahora = time.monotonic()
        with self._lock:
            for c in claves:
                self._vigentes(c, ahora).append(ahora)
            if len(self._eventos) > 5000:  # evita crecer sin límite
                for k in [k for k, q in self._eventos.items() if not q or ahora - q[-1] > self.ventana]:
                    del self._eventos[k]

    def segundos_de_espera(self, *claves: str) -> int:
        """0 si se puede continuar; si no, los segundos que faltan para liberar el bloqueo."""
        ahora = time.monotonic()
        with self._lock:
            espera = 0
            for c in claves:
                q = self._vigentes(c, ahora)
                if len(q) >= self.maximo:
                    espera = max(espera, int(self.ventana - (ahora - q[0])) + 1)
            return espera

    def limpiar(self, *claves: str) -> None:
        with self._lock:
            for c in claves:
                self._eventos.pop(c, None)


# ---------------------------------------------------------------- cabeceras HTTP
_COMUNES = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")


def cabeceras_seguridad(html: bool = False, https: bool = False) -> dict[str, str]:
    cab = dict(_COMUNES)
    if html:
        cab["Content-Security-Policy"] = CSP
    if https:
        cab["Strict-Transport-Security"] = "max-age=31536000"
    return cab


# ---------------------------------------------------------------- log
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def para_log(texto: object, largo: int = 80) -> str:
    """Quita saltos de línea y caracteres de control para que nadie pueda falsificar líneas del log."""
    return _CONTROL.sub("?", str(texto))[:largo]
