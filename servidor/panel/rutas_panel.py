# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Direcciones /admin/... del panel administrativo: páginas, archivos y API JSON.

Controles OWASP en esta capa:
  · A5 Control de acceso: toda la API exige sesión; las acciones de cambio solo el área de Soporte;
    con contraseña temporal solo se permite cambiarla. Los rechazos quedan en la auditoría.
  · A5 CSRF: las acciones POST exigen la cabecera propia X-Requested-With (un formulario de otro sitio
    no puede enviarla) y la cookie es SameSite=Strict.
  · A3 / A2: cookie HttpOnly, SameSite=Strict y Secure cuando el panel usa HTTPS.
  · A8: solo se acepta JSON con tamaño máximo; nunca se deserializan objetos.
"""
from __future__ import annotations

import json
import re
from urllib.parse import parse_qs, urlsplit

from ..seguridad import cabeceras_seguridad
from .autenticacion import DURACION_MAXIMA_SESION
from .gestion_usuarios import AREAS
from .metricas import rango_fechas

COOKIE = "castillo_admin"
TAMANO_MAXIMO_JSON = 4096
TIPOS_ESTATICOS = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}


# ---------------------------------------------------------------- utilidades
def _leer_json(handler) -> dict:
    try:
        largo = int(handler.headers.get("Content-Length", 0))
        if 0 < largo <= TAMANO_MAXIMO_JSON:
            datos = json.loads(handler.rfile.read(largo).decode("utf-8"))
            return datos if isinstance(datos, dict) else {}
    except (ValueError, UnicodeDecodeError):
        pass
    return {}


def _token(handler) -> str | None:
    for parte in handler.headers.get("Cookie", "").split(";"):
        nombre, _, valor = parte.strip().partition("=")
        if nombre == COOKIE and valor:
            return valor
    return None


def _cookie(panel, valor: str, segundos: int) -> str:
    segura = "; Secure" if panel.con_https else ""
    return f"{COOKIE}={valor}; Path=/admin; HttpOnly; SameSite=Strict; Max-Age={segundos}{segura}"


def _pagina(handler, panel, nombre: str) -> None:
    web = panel.carpeta_web
    html = (web / nombre).read_text(encoding="utf-8")
    # ?v=<fecha> en CSS/JS para que el navegador nunca use una versión vieja
    html = re.sub(r'(src|href)="/admin/static/([^"?]+)"',
                  lambda m: f'{m.group(1)}="/admin/static/{m.group(2)}?v={int((web / m.group(2)).stat().st_mtime)}"', html)
    handler._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8",
                    extra=cabeceras_seguridad(html=True, https=panel.con_https))


def _denegar(handler, panel, usuario, ruta: str, motivo: str):
    panel.auditoria.registrar("acceso_denegado", f"{ruta}: {motivo}", handler._ip(), usuario)
    return handler._json(403, {"ok": False, "error": motivo})


# ---------------------------------------------------------------- GET
def manejar_get(handler, panel, ruta: str) -> None:
    usuario = panel.autenticacion.usuario_de(_token(handler))
    qs = parse_qs(urlsplit(handler.path).query)

    if ruta.startswith("/admin/static/"):
        nombre = ruta.rsplit("/", 1)[-1]
        archivo = panel.carpeta_web / nombre
        if not re.fullmatch(r"[\w.-]+\.(css|js|svg)", nombre) or not archivo.is_file():  # sin rutas con ../
            return handler._enviar(404, b"Not found")
        return handler._enviar(200, archivo.read_bytes(), TIPOS_ESTATICOS[archivo.suffix], "no-cache")

    if ruta in ("/admin/login", "/admin/login/"):
        if usuario:
            return handler._enviar(302, extra={"Location": "/admin/"})
        return _pagina(handler, panel, "login.html")
    if ruta in ("/admin", "/admin/"):
        if not usuario:
            return handler._enviar(302, extra={"Location": "/admin/login"})
        return _pagina(handler, panel, "panel.html")

    # --- API: requiere sesión
    if not usuario:
        return handler._json(401, {"ok": False, "error": "Sesión expirada. Vuelve a ingresar."})
    if ruta == "/admin/api/yo":
        return handler._json(200, {"ok": True, "usuario": usuario["usuario"], "nombre": usuario["nombre"],
                                   "rol": usuario["rol"], "area": AREAS.get(usuario["rol"], ""),
                                   "debeCambiar": bool(usuario["debe_cambiar"])})
    if usuario["debe_cambiar"]:  # con contraseña temporal solo puede cambiarla
        return handler._json(403, {"ok": False, "error": "Debes cambiar tu contraseña temporal.", "debeCambiar": True})
    if ruta in ("/admin/api/usuarios", "/admin/api/auditoria"):
        if usuario["rol"] != "soporte":
            return _denegar(handler, panel, usuario, ruta,
                            "Solo el área de Soporte, Redes y Telecomunicaciones puede ver esta sección.")
        if ruta == "/admin/api/usuarios":
            return handler._json(200, {"usuarios": panel.usuarios.listar(), "areas": AREAS, "yo": usuario["id"]})
        return handler._json(200, {"eventos": panel.auditoria.ultimos()})
    if ruta == "/admin/api/dashboard":
        return handler._json(200, panel.metricas.resumen(*rango_fechas(qs)))
    if ruta == "/admin/api/clientes":
        return handler._json(200, panel.metricas.clientes(qs))
    if ruta == "/admin/api/antenas":
        return handler._json(200, panel.metricas.antenas(*rango_fechas(qs)))
    m = re.fullmatch(r"/admin/api/clientes/(\d{1,10})", ruta)
    if m:
        datos = panel.metricas.cliente(int(m.group(1)))
        return handler._json(200, datos) if datos else handler._json(404, {"ok": False, "error": "Cliente no encontrado"})
    if ruta == "/admin/exportar.csv":
        d, h = rango_fechas(qs)
        panel.auditoria.registrar("exportacion", f"Excel de visitas {d} a {h}", handler._ip(), usuario)
        return handler._enviar(200, panel.bd.exportar_csv(d, h), "text/csv; charset=utf-8", extra={
            "Content-Disposition": f'attachment; filename="clientes-wifi-{d}-a-{h}.csv"'})
    handler._json(404, {"ok": False, "error": "No encontrado"})


# ---------------------------------------------------------------- POST
def manejar_post(handler, panel, ruta: str) -> None:
    if handler.headers.get("X-Requested-With") != "castillo-admin":  # protección CSRF
        return handler._json(403, {"ok": False, "error": "Solicitud no permitida."})
    ip = handler._ip()

    if ruta == "/admin/api/login":
        datos = _leer_json(handler)
        codigo = str(datos.get("usuario", ""))[:60].strip()
        clave = str(datos.get("clave", ""))[:200]
        if not codigo or not clave:
            return handler._json(400, {"ok": False, "error": "Ingresa tu usuario y contraseña."})
        token, error = panel.autenticacion.iniciar_sesion(codigo, clave, ip, handler.headers.get("User-Agent", ""))
        if not token:
            return handler._json(429 if "intentos" in error else 401, {"ok": False, "error": error})
        return handler._enviar(200, b'{"ok": true}', "application/json; charset=utf-8",
                               extra={"Set-Cookie": _cookie(panel, token, int(DURACION_MAXIMA_SESION.total_seconds()))})
    if ruta == "/admin/api/logout":
        panel.autenticacion.cerrar_sesion(_token(handler))
        return handler._enviar(200, b'{"ok": true}', "application/json; charset=utf-8",
                               extra={"Set-Cookie": _cookie(panel, "", 0)})

    # --- acciones que requieren sesión
    token = _token(handler)
    quien = panel.autenticacion.usuario_de(token)
    if not quien:
        return handler._json(401, {"ok": False, "error": "Sesión expirada. Vuelve a ingresar."})
    responder = lambda error: (handler._json(400, {"ok": False, "error": error}) if error  # noqa: E731
                               else handler._json(200, {"ok": True}))

    if ruta == "/admin/api/mi-clave":  # disponible para todos, incluso con contraseña temporal
        datos = _leer_json(handler)
        return responder(panel.autenticacion.cambiar_mi_clave(quien, str(datos.get("actual", ""))[:200],
                                                              str(datos.get("nueva", ""))[:200], ip, token))
    if quien["debe_cambiar"]:
        return handler._json(403, {"ok": False, "error": "Debes cambiar tu contraseña temporal.", "debeCambiar": True})
    if quien["rol"] != "soporte":
        return _denegar(handler, panel, quien, ruta,
                        "Solo el área de Soporte, Redes y Telecomunicaciones puede hacer cambios.")

    if ruta == "/admin/api/antenas":
        datos = _leer_json(handler)
        return responder(panel.metricas.guardar_antena(str(datos.get("mac", "")), str(datos.get("nombre", "")),
                                                       str(datos.get("zona", "")), quien, ip))
    if ruta == "/admin/api/usuarios":
        datos = _leer_json(handler)
        return responder(panel.usuarios.crear(quien, str(datos.get("usuario", "")), str(datos.get("nombre", "")),
                                              str(datos.get("rol", "")), str(datos.get("clave", ""))[:200], ip))
    m = re.fullmatch(r"/admin/api/usuarios/(\d{1,10})", ruta)
    if m:
        datos = {k: v for k, v in _leer_json(handler).items() if k in ("nombre", "rol", "activo", "clave")}
        return responder(panel.usuarios.actualizar(quien, int(m.group(1)), datos, ip))
    handler._json(404, {"ok": False, "error": "No encontrado"})
