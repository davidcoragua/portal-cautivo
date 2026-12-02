# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Colaboradores con acceso al panel y registro de auditoría (OWASP A5 y A10)."""
from __future__ import annotations

import logging
import re

from ..seguridad import error_politica_clave, hash_clave, para_log

log = logging.getLogger("portal.usuarios")

# Solo estas dos áreas ingresan al panel
AREAS = {
    "soporte": "Soporte, Redes y Telecomunicaciones",  # acceso total: usuarios, antenas, auditoría
    "comercial": "Área Comercial",                      # métricas, clientes y Excel (solo lectura)
}
CODIGO_RE = re.compile(r"^[A-Za-z0-9._-]{3,30}$")


class Auditoria:
    """Bitácora de lo que ocurre en el panel: ingresos, intentos fallidos, cambios y exportaciones."""

    def __init__(self, bd):
        self.bd = bd

    def registrar(self, accion: str, detalle: str = "", ip: str = "", usuario=None, codigo: str = "") -> None:
        with self.bd.conexion() as c:
            c.execute("INSERT INTO TB_CH_PR_CHBD001_AUDITORIA (usuario_id, codigo_usuario, accion, detalle, ip) VALUES (?, ?, ?, ?, ?)",
                      (usuario["id"] if usuario else None, para_log(usuario["usuario"] if usuario else codigo, 60),
                       accion, para_log(detalle, 300), ip))

    def ultimos(self, limite: int = 60) -> list[dict]:
        with self.bd.conexion() as c:
            return [dict(f) for f in c.execute(
                "SELECT registrado_en AS fecha, codigo_usuario AS usuario, accion, detalle, ip "
                "FROM TB_CH_PR_CHBD001_AUDITORIA ORDER BY id DESC LIMIT ?", (limite,))]


class GestionUsuarios:
    def __init__(self, bd, auditoria: Auditoria):
        self.bd, self.auditoria = bd, auditoria

    def crear_o_actualizar(self, codigo: str, clave: str, nombre: str = "", rol: str = "soporte") -> None:
        """Usado por el arranque y por `python -m servidor crear-admin` (siempre deja la cuenta activa)."""
        with self.bd.conexion() as c:
            c.execute(
                """INSERT INTO TB_CH_PR_CHBD001_USUARIO (codigo, nombre, clave_hash, rol) VALUES (?, ?, ?, ?)
                   ON CONFLICT (codigo) DO UPDATE SET clave_hash = excluded.clave_hash, rol = excluded.rol,
                       nombre = CASE WHEN excluded.nombre <> '' THEN excluded.nombre ELSE TB_CH_PR_CHBD001_USUARIO.nombre END,
                       es_activo = 1, debe_cambiar_clave = 0""",
                (codigo.strip(), nombre.strip() or codigo.strip().capitalize(), hash_clave(clave), rol),
            )

    def asegurar_cuenta_inicial(self, codigo: str, clave: str) -> None:
        """Crea la primera cuenta (área Soporte) desde ADMIN_USER / ADMIN_PASS si la base no tiene ninguna."""
        with self.bd.conexion() as c:
            if c.execute("SELECT COUNT(*) FROM TB_CH_PR_CHBD001_USUARIO").fetchone()[0]:
                return
        if not clave:
            log.warning("⚠ No hay cuentas en el panel. Crea una con:  python -m servidor crear-admin <código>")
            return
        error = error_politica_clave(clave, codigo)
        if error:  # OWASP A2/A6: nunca arrancar con una contraseña inicial débil
            log.error("✖ ADMIN_PASS no cumple la política de contraseñas (%s) No se creó la cuenta inicial.", error)
            return
        self.crear_o_actualizar(codigo, clave, "Administrador")
        log.info('✔ Cuenta inicial "%s" creada desde ADMIN_USER / ADMIN_PASS', para_log(codigo))

    def listar(self) -> list[dict]:
        with self.bd.conexion() as c:
            return [dict(f) for f in c.execute(
                """SELECT id, codigo AS usuario, nombre, rol, es_activo AS activo, debe_cambiar_clave AS debe_cambiar,
                          creado_en, ultimo_acceso_en AS ultimo_acceso
                   FROM TB_CH_PR_CHBD001_USUARIO ORDER BY es_activo DESC, rol, nombre COLLATE NOCASE""")]

    def crear(self, quien, codigo: str, nombre: str, rol: str, clave: str, ip: str) -> str | None:
        codigo, nombre = codigo.strip().upper(), " ".join(nombre.split())[:60]
        if not CODIGO_RE.match(codigo):
            return "El código de colaborador debe tener de 3 a 30 letras o números (ej. CH0347)."
        if len(nombre) < 3:
            return "Escribe el nombre completo del colaborador."
        if rol not in AREAS:
            return "Elige el área del colaborador."
        error = error_politica_clave(clave, codigo)
        if error:
            return error
        with self.bd.conexion() as c:
            if c.execute("SELECT 1 FROM TB_CH_PR_CHBD001_USUARIO WHERE codigo = ?", (codigo,)).fetchone():
                return f"Ya existe una cuenta con el código {codigo}."
            c.execute("INSERT INTO TB_CH_PR_CHBD001_USUARIO (codigo, nombre, clave_hash, rol, debe_cambiar_clave) VALUES (?, ?, ?, ?, 1)",
                      (codigo, nombre, hash_clave(clave), rol))
        self.auditoria.registrar("usuario_creado", f"{codigo} · {nombre} · {AREAS[rol]}", ip, quien)
        return None

    def actualizar(self, quien, uid: int, datos: dict, ip: str) -> str | None:
        with self.bd.conexion() as c:
            u = c.execute("SELECT id, codigo AS usuario, rol, es_activo AS activo FROM TB_CH_PR_CHBD001_USUARIO WHERE id = ?",
                          (uid,)).fetchone()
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
                error = error_politica_clave(str(datos["clave"]), u["usuario"])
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
            # Los nombres de columna vienen de este código (nunca del usuario): no hay riesgo de inyección
            c.execute(f"UPDATE TB_CH_PR_CHBD001_USUARIO SET {', '.join(k + ' = ?' for k in cambios)} WHERE id = ?",
                      [*cambios.values(), uid])
            if cerrar_sesiones:
                c.execute("DELETE FROM TB_CH_PR_CHBD001_SESION WHERE usuario_id = ?", (uid,))
        self.auditoria.registrar("usuario_modificado", f"{u['usuario']}: " + ", ".join(detalle), ip, quien)
        return None
