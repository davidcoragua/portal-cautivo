# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Servidor web: portal WiFi «El Rey Invita» y panel administrativo, en puertos separados.

  Puerto del portal (80)   GET  /, /guest/s/<sitio>/   → pantallas del visitante (UniFi redirige aquí)
                           POST /api/registro          → alta del visitante (registro_visitantes.py)
  Puerto del panel (8088)  /admin/...                  → panel administrativo (panel/rutas_panel.py)

Controles OWASP: cabeceras de seguridad en todas las respuestas (A6/A7), sin exponer la versión del
servidor (A6), errores genéricos al usuario y detalle solo en el log (A6/A10), archivos estáticos sin
salir de su carpeta (A5), HTTPS opcional en el panel (A3) y log en archivo rotativo (A10).
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import mimetypes
import re
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from .acceso_datos import AccesoDatos
from .conexion_unifi import ClienteUniFi, UniFiError
from .configuracion import Configuracion, leer_configuracion
from .panel import PanelAdministrativo
from .panel import rutas_panel
from .registro_visitantes import RegistroVisitantes
from .seguridad import cabeceras_seguridad

log = logging.getLogger("portal")

PREFIJO_UNIFI = re.compile(r"^/guest/s/[^/]+")   # UniFi envía a /guest/s/<sitio>/
EXT_RECURSO = re.compile(r"\.(jpe?g|png|webp|avif|svg|ico|css|js|json|txt|ttf)$", re.IGNORECASE)
REF_VERSIONABLE = re.compile(r"""(["'(])((?:css|js|assets/img)/[^"'()?]+\.(?:css|js|jpe?g|png|webp|avif))(?=["')])""")
DATA_HD = re.compile(r'data-hd="([^"]+)"')
TAMANO_MAXIMO_REGISTRO = 16 * 1024
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/ttf", ".ttf")


class Aplicacion:
    """Servicios compartidos por todas las peticiones."""

    def __init__(self, cfg: Configuracion):
        self.cfg = cfg
        self.bd = AccesoDatos(cfg.ruta_bd)
        self.unifi = (ClienteUniFi(cfg.unifi_url, cfg.unifi_usuario, cfg.unifi_clave, cfg.unifi_sitio,
                                   cfg.unifi_os, cfg.unifi_inseguro) if cfg.unifi_url else None)
        self.registro = RegistroVisitantes(self.bd, self.unifi, cfg)
        self.panel = PanelAdministrativo(self.bd, cfg)
        self.panel.usuarios.asegurar_cuenta_inicial(cfg.admin_usuario, cfg.admin_clave)

    def _version(self, rel: str) -> str:
        return format(int((self.cfg.carpeta_portal / rel).stat().st_mtime * 1000), "x")

    def versionar(self, html: str) -> str:
        """Agrega ?v=<fecha de modificación> a CSS/JS/imágenes para que ningún navegador use copias viejas."""
        def foto_hd(m):
            try:
                return f'{m.group(0)} data-hd-v="{self._version("assets/img/4k/" + m.group(1))}"'
            except OSError:
                return m.group(0)

        def recurso(m):
            try:
                return f"{m.group(1)}{m.group(2)}?v={self._version(m.group(2))}"
            except OSError:
                return m.group(0)

        return REF_VERSIONABLE.sub(recurso, DATA_HD.sub(foto_hd, html))


class Manejador(BaseHTTPRequestHandler):
    app: Aplicacion                # se asigna al arrancar
    modo = "ambos"                 # "portal" (puerto del WiFi), "panel" (puerto del panel) o "ambos"
    con_https = False
    server_version = "Servidor"    # A6: no anunciar programa ni versión
    sys_version = ""
    timeout = 30                   # segundos: corta conexiones que se quedan abiertas sin enviar nada

    def log_message(self, fmt, *args):  # el log por petición de http.server se reemplaza por el nuestro
        pass

    # -------------------------------------------------------------- respuestas
    def _enviar(self, estado: int, cuerpo: bytes = b"", tipo: str = "text/plain; charset=utf-8",
                cache: str = "no-store", extra: dict | None = None) -> None:
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", cache)
        cabeceras = cabeceras_seguridad(https=self.con_https)
        cabeceras.update(extra or {})
        for nombre, valor in cabeceras.items():
            self.send_header(nombre, valor)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def _json(self, estado: int, obj: dict) -> None:
        self._enviar(estado, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _ip(self) -> str:
        return self.client_address[0]

    # -------------------------------------------------------------- GET
    def do_GET(self):
        ruta = urlsplit(self.path).path
        es_panel = ruta == "/admin" or ruta.startswith("/admin/")
        try:
            if self.modo == "panel":
                if ruta == "/":
                    return self._enviar(302, extra={"Location": "/admin/"})
                if es_panel:
                    return rutas_panel.manejar_get(self, self.app.panel, ruta)
                if ruta.startswith(("/assets/img/", "/assets/fonts/")):  # logo, foto del login y letra Manrope
                    return self._estatico(ruta)
                return self._enviar(404, b"Not found")
            if es_panel:
                if self.modo == "portal":  # el panel no existe en el puerto del WiFi
                    return self._enviar(404, b"Not found")
                return rutas_panel.manejar_get(self, self.app.panel, ruta)
            # /guest/s/default → /guest/s/default/ (para que las rutas relativas funcionen)
            if PREFIJO_UNIFI.match(ruta) and PREFIJO_UNIFI.sub("", ruta) == "":
                consulta = urlsplit(self.path).query
                return self._enviar(302, extra={"Location": ruta + "/" + ("?" + consulta if consulta else "")})
            return self._estatico(ruta)
        except Exception:  # noqa: BLE001 — el detalle va al log; al usuario, un mensaje genérico
            log.exception("Error atendiendo %s", self.path[:200])
            self._json(500, {"ok": False, "error": "Error interno"})

    do_HEAD = do_GET

    # -------------------------------------------------------------- POST
    def do_POST(self):
        ruta = urlsplit(self.path).path
        try:
            if ruta.startswith("/admin/api/") and self.modo != "portal":
                return rutas_panel.manejar_post(self, self.app.panel, ruta)
            if ruta == "/api/registro" and self.modo != "panel":
                return self._registro()
            return self._enviar(405, b"Method not allowed")
        except Exception:  # noqa: BLE001
            log.exception("Error en %s", ruta[:200])
            self._json(500, {"ok": False, "error": "Error interno. Inténtalo de nuevo."})

    def _registro(self) -> None:
        try:
            largo = int(self.headers.get("Content-Length", 0))
        except ValueError:
            largo = 0
        if not 0 < largo <= TAMANO_MAXIMO_REGISTRO:
            return self._json(400, {"ok": False, "error": "Solicitud inválida."})
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            datos = None
        if not isinstance(datos, dict):
            return self._json(400, {"ok": False, "error": "Solicitud inválida."})
        estado, respuesta = self.app.registro.registrar(datos, self._ip(), self.headers.get("User-Agent", ""))
        self._json(estado, respuesta)

    # -------------------------------------------------------------- archivos estáticos del portal
    def _estatico(self, ruta: str) -> None:
        base = self.app.cfg.carpeta_portal.resolve()
        rel = PREFIJO_UNIFI.sub("", ruta) or "/"
        if rel.endswith("/"):
            rel += "index.html"
        archivo = (base / unquote(rel).lstrip("/")).resolve()
        if base not in archivo.parents:  # A5: nunca servir archivos fuera de web/portal-wifi
            return self._enviar(403, b"Forbidden")
        if not archivo.is_file():
            if EXT_RECURSO.search(rel):
                return self._enviar(404, b"Not found")  # ej. foto 4K faltante: el portal usa la liviana
            archivo = base / "index.html"  # cualquier otra dirección muestra el portal
        if archivo.suffix == ".html":
            html = self.app.versionar(archivo.read_text(encoding="utf-8"))
            return self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8",
                                extra=cabeceras_seguridad(html=True, https=self.con_https))
        tipo = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo == "application/json":
            tipo += "; charset=utf-8"
        cache = "no-cache" if archivo.suffix in (".css", ".js") else "public, max-age=86400"
        self._enviar(200, archivo.read_bytes(), tipo, cache)


# ---------------------------------------------------------------- arranque
def _configurar_log(cfg: Configuracion) -> None:
    """Consola + archivo rotativo datos/logs/portal.log (5 archivos de 2 MB) — OWASP A10."""
    for flujo in (sys.stdout, sys.stderr):  # la consola de Windows no es UTF-8 por defecto
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    cfg.carpeta_logs.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    archivo = logging.handlers.RotatingFileHandler(cfg.carpeta_logs / "portal.log", maxBytes=2_000_000,
                                                   backupCount=5, encoding="utf-8")
    consola = logging.StreamHandler()
    for h in (archivo, consola):
        h.setFormatter(formato)
    logging.basicConfig(level=logging.INFO, handlers=[archivo, consola], force=True)


def _abrir(host: str, puerto: int, manejador, que: str, variable: str) -> ThreadingHTTPServer:
    try:
        s = ThreadingHTTPServer((host, puerto), manejador)
    except OSError as e:
        log.error("✖ No se pudo abrir el puerto %s para %s (%s).", puerto, que, e.strerror or e)
        log.error("  Otro programa lo está usando o Windows lo tiene reservado. Elige otro en .env (%s=...).", variable)
        raise SystemExit(1) from None
    s.daemon_threads = True
    return s


def ejecutar() -> None:
    cfg = leer_configuracion()
    _configurar_log(cfg)
    app = Aplicacion(cfg)
    Manejador.app = app
    mostrar = lambda h: "localhost" if h == "0.0.0.0" else h  # noqa: E731

    separado = cfg.admin_puerto and cfg.admin_puerto != cfg.puerto
    ManejadorPortal = type("ManejadorPortal", (Manejador,), {"modo": "portal" if separado else "ambos"})
    servidor = _abrir(cfg.host, cfg.puerto, ManejadorPortal, "el portal", "PORT")
    log.info("🏰 Portal WiFi «El Rey Invita»: http://%s:%s/  ·  BD: %s", mostrar(cfg.host), cfg.puerto, cfg.ruta_bd)

    servidor_panel = None
    if separado:
        ManejadorPanel = type("ManejadorPanel", (Manejador,), {"modo": "panel", "con_https": cfg.panel_con_https})
        servidor_panel = _abrir(cfg.admin_host, cfg.admin_puerto, ManejadorPanel, "el panel administrativo", "ADMIN_PORT")
        esquema = "http"
        if cfg.panel_con_https:  # A3: cifrar el panel (contraseñas y datos personales) dentro de la red
            contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexto.minimum_version = ssl.TLSVersion.TLSv1_2
            contexto.load_cert_chain(cfg.admin_certificado, cfg.admin_llave)
            aceptar = servidor_panel.get_request

            def aceptar_con_tls():  # el saludo TLS se hace en el hilo de cada conexión, no en el que acepta
                conexion, direccion = aceptar()
                return contexto.wrap_socket(conexion, server_side=True, do_handshake_on_connect=False), direccion
            servidor_panel.get_request = aceptar_con_tls
            esquema = "https"
        threading.Thread(target=servidor_panel.serve_forever, name="panel", daemon=True).start()
        log.info("🔐 Panel administrativo:   %s://%s:%s/admin", esquema, mostrar(cfg.admin_host), cfg.admin_puerto)
        if not cfg.panel_con_https:
            log.warning("⚠ El panel usa HTTP sin cifrar. Configura ADMIN_TLS_CERT y ADMIN_TLS_KEY para usar HTTPS.")
    else:
        log.info("🔐 Panel administrativo:   http://%s:%s/admin", mostrar(cfg.host), cfg.puerto)

    if app.unifi:
        try:
            app.unifi.login()
            log.info('✔ Conectado a UniFi (%s) · sitio "%s"',
                     "UniFi OS" if app.unifi.unifi_os else "controlador clásico", app.unifi.sitio)
        except UniFiError as e:
            log.error("✖ No se pudo iniciar sesión en UniFi: %s", e)
        if cfg.unifi_inseguro:
            log.warning("⚠ No se verifica el certificado de UniFi (UNIFI_INSECURE=true). Úsalo solo dentro de la red interna.")
    else:
        log.warning("⚠ UNIFI_URL no definido: modo demo (se guardan registros, no se autoriza a nadie).")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        log.info("Servidor detenido.")
    finally:
        servidor.server_close()
        if servidor_panel:
            servidor_panel.shutdown()
            servidor_panel.server_close()
