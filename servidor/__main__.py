"""Arranque y utilidades.

  python -m servidor                                          → inicia el portal y el panel
  python -m servidor crear-admin <código> "Nombre" [soporte|comercial]
        → crea una cuenta del panel (o cambia su contraseña). Por defecto: soporte.
          soporte   = Soporte, Redes y Telecomunicaciones (acceso total)
          comercial = Área Comercial (métricas, clientes y Excel)
"""
import getpass
import sys


def crear_admin(args: list[str]) -> None:
    from .panel_admin import AREAS, CODIGO_RE, Admin
    from .config import leer_config
    from .base_datos import BaseDatos

    if not args:
        sys.exit(__doc__)
    codigo = args[0].strip().upper()
    nombre = args[1] if len(args) > 1 else ""
    rol = (args[2] if len(args) > 2 else "soporte").lower()
    if not CODIGO_RE.match(codigo):
        sys.exit("El código debe tener de 3 a 30 letras o números (ej. CH0347).")
    if rol not in AREAS:
        sys.exit("Área no válida. Usa: soporte o comercial.")
    clave = getpass.getpass(f"Contraseña para {codigo}: ")
    error = Admin._validar_clave(clave, codigo)
    if error:
        sys.exit(error)
    if clave != getpass.getpass("Repite la contraseña: "):
        sys.exit("Las contraseñas no coinciden.")
    cfg = leer_config()
    admin = Admin(BaseDatos(cfg.ruta_bd), cfg)
    admin.crear_o_actualizar(codigo, clave, nombre, rol)
    admin.auditar("usuario_creado", f"{codigo} · {nombre or '-'} · {AREAS[rol]} (desde la terminal)", "terminal", codigo=codigo)
    print(f"✔ Cuenta {codigo} lista ({AREAS[rol]}). Ingresa en http://<servidor>:{cfg.admin_puerto}/admin")


for flujo in (sys.stdout, sys.stderr):
    try:
        flujo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

if len(sys.argv) > 1 and sys.argv[1] == "crear-admin":
    crear_admin(sys.argv[2:])
else:
    from .servidor_http import ejecutar

    ejecutar()
