"""Configuración del portal: lee variables de entorno y el archivo .env de la raíz."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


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


def _int(nombre: str, defecto: int) -> int:
    try:
        return int(os.environ.get(nombre, defecto))
    except ValueError:
        return defecto


@dataclass(frozen=True)
class Config:
    puerto: int
    host: str
    admin_puerto: int
    admin_host: str
    carpeta_publica: Path
    ruta_bd: Path
    minutos_invitado: int
    subida_kbps: int
    bajada_kbps: int
    cuota_mb: int
    version_terminos: str
    admin_usuario: str
    admin_clave: str
    confiar_proxy: bool
    unifi_url: str
    unifi_usuario: str
    unifi_clave: str
    unifi_sitio: str
    unifi_os: str
    unifi_inseguro: bool


NOMBRE_BD = "BD_CH_PortalCautivo"  # código de la base: CHBD001


def _ruta_bd(datos: Path) -> Path:
    """data/BD_CH_PortalCautivo.db. Si solo existe el archivo de versiones anteriores (data/portal.db),
    se copian sus datos al nuevo nombre; el archivo antiguo se conserva como respaldo."""
    nueva, antigua = datos / f"{NOMBRE_BD}.db", datos / "portal.db"
    if not nueva.exists() and antigua.exists():
        import sqlite3
        with sqlite3.connect(antigua) as origen, sqlite3.connect(nueva) as destino:
            origen.backup(destino)
        print(f"⚙ Base de datos copiada de {antigua.name} a {nueva.name} (el archivo anterior se conserva)", flush=True)
    return nueva


def leer_config() -> Config:
    cargar_env()
    e = os.environ.get
    datos = Path(e("DATA_DIR") or RAIZ / "data")
    return Config(
        puerto=_int("PORT", 80),
        host=e("HOST", "0.0.0.0"),
        admin_puerto=_int("ADMIN_PORT", 8088),
        admin_host=e("ADMIN_HOST") or e("HOST", "0.0.0.0"),
        carpeta_publica=RAIZ / "web" / "portal-wifi",
        ruta_bd=Path(e("DB_PATH")) if e("DB_PATH") else _ruta_bd(datos),
        minutos_invitado=_int("GUEST_MINUTES", 240),
        subida_kbps=_int("GUEST_UP_KBPS", 0),
        bajada_kbps=_int("GUEST_DOWN_KBPS", 0),
        cuota_mb=_int("GUEST_QUOTA_MB", 0),
        version_terminos=e("TERMINOS_VERSION", "2026-11"),
        admin_usuario=e("ADMIN_USER", "admin"),
        admin_clave=e("ADMIN_PASS", ""),
        confiar_proxy=e("TRUST_PROXY", "false").lower() == "true",
        unifi_url=e("UNIFI_URL", ""),
        unifi_usuario=e("UNIFI_USER", ""),
        unifi_clave=e("UNIFI_PASS", ""),
        unifi_sitio=e("UNIFI_SITE", "default"),
        unifi_os=e("UNIFI_OS", "auto"),
        unifi_inseguro=e("UNIFI_INSECURE", "true").lower() != "false",
    )
