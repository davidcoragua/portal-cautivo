# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Cliente mínimo de la API de UniFi Network (solo librería estándar).

Soporta:
- Consolas UniFi OS (UDM, UDR, UCG, Cloud Key Gen2+): /api/auth/login + prefijo /proxy/network
- Controlador clásico / auto-hospedado (puerto 8443): /api/login
"""
from __future__ import annotations

import http.client
import json
import ssl
import threading
from urllib.parse import quote, urlsplit


class UniFiError(Exception):
    pass


class ClienteUniFi:
    def __init__(self, url: str, usuario: str, clave: str, sitio: str = "default",
                 unifi_os: str = "auto", inseguro: bool = True, timeout: float = 10):
        p = urlsplit(url)
        self.https = p.scheme == "https"
        self.host = p.hostname or "localhost"
        self.puerto = p.port or (443 if self.https else 80)
        self.usuario, self.clave, self.sitio = usuario, clave, sitio or "default"
        self.unifi_os: bool | None = {"true": True, "false": False}.get(str(unifi_os).lower())
        self.timeout = timeout
        self.ctx = ssl._create_unverified_context() if inseguro else ssl.create_default_context()  # noqa: S323
        self.cookies: dict[str, str] = {}
        self.csrf: str | None = None
        self._lock = threading.Lock()  # una llamada a la vez: comparte cookies y token

    # ------------------------------------------------------------------
    def _peticion(self, metodo: str, ruta: str, cuerpo: dict | None = None) -> tuple[int, dict | None]:
        headers = {"Accept": "application/json"}
        datos = None
        if cuerpo is not None:
            datos = json.dumps(cuerpo).encode()
            headers["Content-Type"] = "application/json"
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if self.csrf:
            headers["X-CSRF-Token"] = self.csrf
        conn = (http.client.HTTPSConnection(self.host, self.puerto, timeout=self.timeout, context=self.ctx)
                if self.https else http.client.HTTPConnection(self.host, self.puerto, timeout=self.timeout))
        try:
            conn.request(metodo, ruta, body=datos, headers=headers)
            r = conn.getresponse()
            texto = r.read().decode("utf-8", "replace")
            for c in r.headers.get_all("Set-Cookie") or []:
                par = c.split(";", 1)[0]
                if "=" in par:
                    k, v = par.split("=", 1)
                    self.cookies[k.strip()] = v.strip()
            csrf = r.headers.get("X-CSRF-Token") or r.headers.get("X-Updated-CSRF-Token")
            if csrf:
                self.csrf = csrf
            try:
                js = json.loads(texto) if texto else None
            except ValueError:
                js = None
            return r.status, js
        except (OSError, http.client.HTTPException) as e:
            raise UniFiError(f"No se pudo contactar a UniFi: {e}") from e
        finally:
            conn.close()

    def _detectar(self) -> bool:
        if self.unifi_os is None:
            # UniFi OS responde 200 en "/"; el controlador clásico redirige (302) a /manage
            estado, _ = self._peticion("GET", "/")
            self.unifi_os = estado == 200
        return self.unifi_os

    def _ruta_api(self, ruta: str) -> str:
        return ("/proxy/network" if self.unifi_os else "") + ruta

    def _login(self) -> None:
        self.cookies, self.csrf = {}, None
        self._detectar()
        ruta = "/api/auth/login" if self.unifi_os else "/api/login"
        estado, js = self._peticion("POST", ruta, {"username": self.usuario, "password": self.clave, "remember": True})
        if estado != 200:
            raise UniFiError(f"Login en UniFi falló (HTTP {estado}). Revisa usuario/clave y que sea una cuenta local.")
        if not self.unifi_os and js and js.get("meta", {}).get("rc") != "ok":
            raise UniFiError("Login en UniFi rechazado: " + js.get("meta", {}).get("msg", "error"))

    def login(self) -> None:
        with self._lock:
            self._login()

    def _llamar(self, metodo: str, ruta: str, cuerpo: dict | None = None) -> dict | None:
        with self._lock:
            if not self.cookies:
                self._login()
            estado, js = self._peticion(metodo, self._ruta_api(ruta), cuerpo)
            if estado in (401, 403):
                self._login()
                estado, js = self._peticion(metodo, self._ruta_api(ruta), cuerpo)
            if estado != 200 or (js and js.get("meta", {}).get("rc") not in (None, "ok")):
                msg = (js or {}).get("meta", {}).get("msg") or f"HTTP {estado}"
                raise UniFiError("UniFi respondió con error: " + msg)
            return js

    # ------------------------------------------------------------------
    def autorizar_invitado(self, mac: str, minutos: int, ap_mac: str = "",
                           subida_kbps: int = 0, bajada_kbps: int = 0, cuota_mb: int = 0) -> dict | None:
        cuerpo: dict = {"cmd": "authorize-guest", "mac": mac.lower(), "minutes": minutos}
        if ap_mac:
            cuerpo["ap_mac"] = ap_mac.lower()
        if subida_kbps:
            cuerpo["up"] = subida_kbps
        if bajada_kbps:
            cuerpo["down"] = bajada_kbps
        if cuota_mb:
            cuerpo["bytes"] = cuota_mb
        return self._llamar("POST", f"/api/s/{quote(self.sitio, safe='')}/cmd/stamgr", cuerpo)
