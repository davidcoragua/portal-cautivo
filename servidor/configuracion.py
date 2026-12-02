# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Configuración del sistema: lee el archivo .env de la raíz y las variables de entorno."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_BD = "BD_CH_PortalCautivo"  # código de la base: CHBD001


@dataclass(frozen=True)
class Configuracion:
    # --- servidor
    puerto: int                 # portal WiFi (UniFi siempre envía al 80)
    host: str
    admin_puerto: int           # panel administrativo, en un puerto aparte
    admin_host: str
    admin_certificado: str      # HTTPS del panel (OWASP A3): ruta al certificado .pem (opcional)
    admin_llave: str            # ...y a su llave privada .pem
    carpeta_portal: Path
    carpeta_panel: Path
    carpeta_logs: Path
    ruta_bd: Path
    # --- acceso de los visitantes
    minutos_invitado: int
    subida_kbps: int
    bajada_kbps: int
    cuota_mb: int
    version_terminos: str
    # --- panel administrativo
    admin_usuario: str
    admin_clave: str
    minutos_inactividad: int    # cierre de sesión por inactividad (OWASP A2)
    # --- consola UniFi
    unifi_url: str
    unifi_usuario: str
    unifi_clave: str
    unifi_sitio: str
    unifi_os: str
    unifi_inseguro: bool

    @property
    def panel_con_https(self) -> bool:
        return bool(self.admin_certificado and self.admin_llave)


def cargar_env(ruta: Path = RAIZ / ".env") -> None:
    """Carga KEY=VALUE de .env sin pisar variables ya definidas en el sistema."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


def _entero(nombre: str, defecto: int) -> int:
    try:
        return int(os.environ.get(nombre, defecto))
    except ValueError:
        return defecto


def leer_configuracion() -> Configuracion:
    cargar_env()
    e = os.environ.get
    datos = Path(e("DATA_DIR") or RAIZ / "datos")
    return Configuracion(
        puerto=_entero("PORT", 80),
        host=e("HOST", "0.0.0.0"),
        admin_puerto=_entero("ADMIN_PORT", 8088),
        admin_host=e("ADMIN_HOST") or e("HOST", "0.0.0.0"),
        admin_certificado=e("ADMIN_TLS_CERT", ""),
        admin_llave=e("ADMIN_TLS_KEY", ""),
        carpeta_portal=RAIZ / "web" / "portal-wifi",
        carpeta_panel=RAIZ / "web" / "panel-admin",
        carpeta_logs=datos / "logs",
        ruta_bd=Path(e("DB_PATH") or datos / f"{NOMBRE_BD}.db"),
        minutos_invitado=_entero("GUEST_MINUTES", 240),
        subida_kbps=_entero("GUEST_UP_KBPS", 0),
        bajada_kbps=_entero("GUEST_DOWN_KBPS", 0),
        cuota_mb=_entero("GUEST_QUOTA_MB", 0),
        version_terminos=e("TERMINOS_VERSION", "2026-11"),
        admin_usuario=e("ADMIN_USER", "admin"),
        admin_clave=e("ADMIN_PASS", ""),
        minutos_inactividad=_entero("ADMIN_IDLE_MINUTES", 30),
        unifi_url=e("UNIFI_URL", ""),
        unifi_usuario=e("UNIFI_USER", ""),
        unifi_clave=e("UNIFI_PASS", ""),
        unifi_sitio=e("UNIFI_SITE", "default"),
        unifi_os=e("UNIFI_OS", "auto"),
        unifi_inseguro=e("UNIFI_INSECURE", "true").lower() != "false",
    )
