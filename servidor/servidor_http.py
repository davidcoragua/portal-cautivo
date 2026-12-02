"""Servidor HTTP del Portal Cautivo (solo librería estándar de Python).

Rutas:
  GET  /  y  /guest/s/<sitio>/     → portal (UniFi redirige a la segunda)
  POST /api/registro               → valida, guarda en la BD y autoriza en UniFi
  GET  /api/salud                  → estado del servidor
  /admin/...                       → panel administrativo (ver panel_admin.py)
"""
from __future__ import annotations

import json
import logging
import mimetypes
import re
import sys
import threading
import time
from collections import defaultdict, deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import panel_admin
from .config import Config, leer_config
from .base_datos import BaseDatos
from .unifi import ClienteUniFi, UniFiError
from .validacion import validar

log = logging.getLogger("portal")

PREFIJO_GUEST = re.compile(r"^/guest/s/[^/]+")
EXT_RECURSO = re.compile(r"\.(jpe?g|png|webp|avif|svg|ico|css|js|json|txt)$", re.IGNORECASE)
REF_VERSIONABLE = re.compile(r"""(["'(])((?:css|js|assets/img)/[^"'()?]+\.(?:css|js|jpe?g|png|webp|avif))(?=["')])""")
DATA_HD = re.compile(r'data-hd="([^"]+)"')
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("text/javascript", ".js")


class LimiteIntentos:
    """Máximo N intentos por IP en una ventana de tiempo."""

    def __init__(self, maximo: int = 8, ventana: float = 60):
        self.maximo, self.ventana = maximo, ventana
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def excedido(self, ip: str) -> bool:
        ahora = time.monotonic()
        with self.lock:
            q = self.hits[ip]
            while q and ahora - q[0] > self.ventana:
                q.popleft()
            q.append(ahora)
            if len(self.hits) > 5000:  # limpieza simple
                for k in [k for k, v in self.hits.items() if not v or ahora - v[-1] > self.ventana]:
                    del self.hits[k]
            return len(q) > self.maximo


class Portal:
    """Estado compartido por todas las peticiones."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.bd = BaseDatos(cfg.ruta_bd)
        self.admin = panel_admin.Admin(self.bd, cfg)
        self.admin.asegurar_admin_inicial()
        self.limite = LimiteIntentos()
        self.unifi = (ClienteUniFi(cfg.unifi_url, cfg.unifi_usuario, cfg.unifi_clave, cfg.unifi_sitio,
                                   cfg.unifi_os, cfg.unifi_inseguro) if cfg.unifi_url else None)

    def mtime36(self, rel: str) -> str:
        n = int((self.cfg.carpeta_publica / rel).stat().st_mtime * 1000)
        dig = "0123456789abcdefghijklmnopqrstuvwxyz"
        s = ""
        while n:
            n, r = divmod(n, 36)
            s = dig[r] + s
        return s or "0"

    def versionar(self, html: str) -> str:
        """Agrega ?v=<fecha de modificación> a CSS/JS/imágenes para que ningún navegador use copias viejas."""
        def hd(m):
            try:
                return f'{m.group(0)} data-hd-v="{self.mtime36("assets/img/4k/" + m.group(1))}"'
            except OSError:
                return m.group(0)

        def ref(m):
            try:
                return f"{m.group(1)}{m.group(2)}?v={self.mtime36(m.group(2))}"
            except OSError:
                return m.group(0)

        return REF_VERSIONABLE.sub(ref, DATA_HD.sub(hd, html))


class Manejador(BaseHTTPRequestHandler):
    portal: Portal  # se asigna al crear el servidor
    server_version = "PortalCastillo/1.0"
    sys_version = ""

    # -------------------- utilidades --------------------
    def log_message(self, fmt, *args):  # silencia el log por petición de http.server
        pass

    def _enviar(self, estado: int, cuerpo: bytes = b"", tipo: str = "text/plain; charset=utf-8",
                cache: str = "no-store", extra: dict | None = None) -> None:
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def _json(self, estado: int, obj: dict) -> None:
        self._enviar(estado, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _ip(self) -> str:
        if self.portal.cfg.confiar_proxy and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[0].strip()
        return self.client_address[0]

    # -------------------- rutas --------------------
    # modo: "portal" (puerto del WiFi), "admin" (puerto del panel) o "ambos" (un solo puerto)
    modo = "ambos"

    def do_GET(self):
        ruta = urlsplit(self.path).path
        es_admin = ruta == "/admin" or ruta.startswith("/admin/")
        try:
            if ruta == "/api/salud":
                p = self.portal
                return self._json(200, {"ok": True, "unifi": bool(p.unifi), "sitio": p.unifi.sitio if p.unifi else None})
            if self.modo == "admin":
                if ruta == "/":
                    return self._enviar(302, extra={"Location": "/admin/"})
                if es_admin:
                    return panel_admin.manejar_get(self, self.portal.admin, ruta)
                if ruta.startswith("/assets/img/"):  # logo y foto del login
                    return self._estatico(ruta)
                return self._enviar(404, b"Not found")
            if es_admin:
                if self.modo == "portal":  # el panel no existe en el puerto del WiFi
                    return self._enviar(404, b"Not found")
                return panel_admin.manejar_get(self, self.portal.admin, ruta)
            # /guest/s/default → /guest/s/default/ (para que las rutas relativas funcionen)
            if PREFIJO_GUEST.match(ruta) and PREFIJO_GUEST.sub("", ruta) == "":
                q = urlsplit(self.path).query
                return self._enviar(302, extra={"Location": ruta + "/" + ("?" + q if q else "")})
            return self._estatico(ruta)
        except Exception:  # noqa: BLE001
            log.exception("Error atendiendo %s", self.path)
            self._json(500, {"ok": False, "error": "Error interno"})

    do_HEAD = do_GET

    def do_POST(self):
        ruta = urlsplit(self.path).path
        if ruta.startswith("/admin/api/") and self.modo != "portal":
            try:
                return panel_admin.manejar_post(self, self.portal.admin, ruta)
            except Exception:  # noqa: BLE001
                log.exception("Error en %s", ruta)
                return self._json(500, {"ok": False, "error": "Error interno"})
        if ruta != "/api/registro" or self.modo == "admin":
            return self._enviar(405, b"Method not allowed")
        try:
            self._registro()
        except Exception:  # noqa: BLE001
            log.exception("Error en /api/registro")
            self._json(500, {"ok": False, "error": "Error interno. Inténtalo de nuevo."})

    # -------------------- archivos estáticos --------------------
    def _estatico(self, ruta: str) -> None:
        base = self.portal.cfg.carpeta_publica
        rel = PREFIJO_GUEST.sub("", ruta) or "/"
        if rel.endswith("/"):
            rel += "index.html"
        archivo = (base / unquote(rel).lstrip("/")).resolve()
        if base.resolve() not in archivo.parents and archivo != base.resolve():
            return self._enviar(403, b"Forbidden")
        if not archivo.is_file():
            if EXT_RECURSO.search(rel):
                return self._enviar(404, b"Not found")  # ej. foto 4K faltante: el portal usa la normal
            archivo = base / "index.html"  # cualquier otra ruta muestra el portal
        if archivo.suffix == ".html":
            html = self.portal.versionar(archivo.read_text(encoding="utf-8"))
            return self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8")
        tipo = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo == "application/json":
            tipo += "; charset=utf-8"
        cache = "no-cache" if archivo.suffix in (".css", ".js") else "public, max-age=86400"
        self._enviar(200, archivo.read_bytes(), tipo, cache)

    # -------------------- registro --------------------
    def _registro(self) -> None:
        p, cfg, ip = self.portal, self.portal.cfg, self._ip()
        if p.limite.excedido(ip):
            return self._json(429, {"ok": False, "error": "Demasiados intentos. Espera un minuto, noble viajero."})
        try:
            largo = int(self.headers.get("Content-Length", 0))
        except ValueError:
            largo = 0
        if not 0 < largo <= 16 * 1024:
            return self._json(400, {"ok": False, "error": "Solicitud inválida."})
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8"))
            assert isinstance(datos, dict)
        except (ValueError, AssertionError):
            return self._json(400, {"ok": False, "error": "Solicitud inválida."})

        r, errores = validar(datos)
        if errores:
            return self._json(422, {"ok": False, "error": "Revisa los datos ingresados.", "campos": errores})
        if p.unifi and not r.mac:
            return self._json(400, {"ok": False, "error": "No detectamos tu dispositivo. Conéctate a la red WiFi del castillo y vuelve a abrir esta página."})

        # 1) Guardar (aunque UniFi falle, el registro queda)
        visita_id = p.bd.registrar_visita(
            r, ip=ip, user_agent=self.headers.get("User-Agent", ""),
            sitio=p.unifi.sitio if p.unifi else "", minutos=cfg.minutos_invitado,
            version_terminos=cfg.version_terminos)

        # 2) Autorizar en UniFi
        if not p.unifi:
            p.bd.marcar_visita(visita_id, "demo")
            log.info("[modo demo] Visita %s: %s %s · %s", visita_id, r.nombre, r.apellido, r.correo)
            return self._json(200, {"ok": True, "minutos": cfg.minutos_invitado})
        try:
            p.unifi.autorizar_invitado(r.mac, cfg.minutos_invitado, r.ap_mac,
                                       cfg.subida_kbps, cfg.bajada_kbps, cfg.cuota_mb)
        except UniFiError as e:
            p.bd.marcar_visita(visita_id, "error", error=str(e))
            log.error("✖ Error autorizando %s: %s", r.mac, e)
            return self._json(502, {"ok": False, "error": "El puente se atascó al abrir el acceso. Inténtalo de nuevo en unos segundos."})
        p.bd.marcar_visita(visita_id, "autorizado", minutos=cfg.minutos_invitado)
        log.info("✔ Autorizado %s (%s %s) por %s min", r.mac, r.nombre, r.apellido, cfg.minutos_invitado)
        self._json(200, {"ok": True, "minutos": cfg.minutos_invitado})


def ejecutar() -> None:
    for flujo in (sys.stdout, sys.stderr):  # la consola de Windows no es UTF-8 por defecto
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    cfg = leer_config()
    portal = Portal(cfg)
    Manejador.portal = portal
    host_txt = lambda h: "localhost" if h == "0.0.0.0" else h  # noqa: E731

    separado = cfg.admin_puerto and cfg.admin_puerto != cfg.puerto
    ManejadorPortal = type("ManejadorPortal", (Manejador,), {"modo": "portal" if separado else "ambos"})
    def abrir(host: str, puerto: int, manejador, que: str) -> ThreadingHTTPServer:
        try:
            s = ThreadingHTTPServer((host, puerto), manejador)
        except OSError as e:
            log.error("✖ No se pudo abrir el puerto %s para %s (%s).", puerto, que, e.strerror or e)
            log.error("  Otro programa lo está usando o Windows lo tiene reservado. Elige otro en .env "
                      "(%s=...) y vuelve a iniciar.", "PORT" if que == "el portal" else "ADMIN_PORT")
            raise SystemExit(1) from None
        s.daemon_threads = True
        return s

    servidor = abrir(cfg.host, cfg.puerto, ManejadorPortal, "el portal")
    log.info("🏰 Portal cautivo (WiFi): http://%s:%s/  ·  BD: %s", host_txt(cfg.host), cfg.puerto, cfg.ruta_bd)

    servidor_admin = None
    if separado:
        ManejadorAdmin = type("ManejadorAdmin", (Manejador,), {"modo": "admin"})
        servidor_admin = abrir(cfg.admin_host, cfg.admin_puerto, ManejadorAdmin, "el panel administrativo")
        threading.Thread(target=servidor_admin.serve_forever, name="panel-admin", daemon=True).start()
        log.info("🔐 Panel administrativo:   http://%s:%s/admin", host_txt(cfg.admin_host), cfg.admin_puerto)
    else:
        log.info("🔐 Panel administrativo:   http://%s:%s/admin", host_txt(cfg.host), cfg.puerto)
    if portal.unifi:
        try:
            portal.unifi.login()
            log.info('✔ Conectado a UniFi (%s) · sitio "%s"',
                     "UniFi OS" if portal.unifi.unifi_os else "controlador clásico", portal.unifi.sitio)
        except UniFiError as e:
            log.error("✖ No se pudo iniciar sesión en UniFi: %s", e)
    else:
        log.warning("⚠ UNIFI_URL no definido: modo demo (se guardan registros, no se autoriza a nadie).")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        log.info("Servidor detenido.")
    finally:
        servidor.server_close()
        if servidor_admin:
            servidor_admin.shutdown()
            servidor_admin.server_close()
