# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Validación de los datos del formulario (mismas reglas que el frontend)."""
from __future__ import annotations

import re
from dataclasses import dataclass

NOMBRE_RE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]{2,60}$")
CORREO_RE = re.compile(r"^[^\s@]{1,64}@[^\s@]+\.[a-z]{2,}$", re.IGNORECASE)
MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
DOC_RE = {
    "DNI": re.compile(r"^\d{8}$"),
    "CE": re.compile(r"^\d{9,12}$"),
    "PAS": re.compile(r"^[A-Z0-9]{6,12}$"),
}
PROCEDENCIA_TIPOS = {"local", "region", "pais"}


@dataclass
class Registro:
    nombre: str
    apellido: str
    tipo_documento: str
    numero_documento: str
    correo: str
    celular: str
    procedencia_tipo: str
    procedencia: str
    acepta_promociones: bool
    mac: str
    ap_mac: str
    ssid: str


def _txt(valor, maximo: int = 100) -> str:
    return valor.strip()[:maximo] if isinstance(valor, str) else ""


def _mac(valor) -> str:
    return _txt(valor, 17).lower().replace("-", ":")


def validar(d: dict) -> tuple[Registro, list[str]]:
    disp = d.get("dispositivo") if isinstance(d.get("dispositivo"), dict) else {}
    r = Registro(
        nombre=_txt(d.get("nombre"), 60),
        apellido=_txt(d.get("apellido"), 60),
        tipo_documento=_txt(d.get("tipoDocumento"), 3).upper(),
        numero_documento=_txt(d.get("documento"), 12).upper(),
        correo=_txt(d.get("correo")).lower(),
        celular=re.sub(r"[^\d+]", "", _txt(d.get("celular"), 20)),
        procedencia_tipo=_txt(d.get("procedenciaTipo"), 10),
        procedencia=_txt(d.get("procedencia"), 80),
        acepta_promociones=d.get("aceptaPromociones") is True,
        mac=_mac(disp.get("mac")),
        ap_mac=_mac(disp.get("ap")),
        ssid=_txt(disp.get("ssid"), 40),
    )
    errores: list[str] = []
    if not NOMBRE_RE.match(r.nombre):
        errores.append("nombre")
    if not NOMBRE_RE.match(r.apellido):
        errores.append("apellido")
    regla = DOC_RE.get(r.tipo_documento)
    if not regla or not regla.match(r.numero_documento):
        errores.append("documento")
    if not CORREO_RE.match(r.correo):
        errores.append("correo")
    if not re.fullmatch(r"\+\d{7,17}", r.celular) or (
        r.celular.startswith("+51") and not re.fullmatch(r"\+519\d{8}", r.celular)
    ):
        errores.append("celular")
    if r.procedencia_tipo not in PROCEDENCIA_TIPOS or not r.procedencia:
        errores.append("procedencia")
    if d.get("aceptaTerminos") is not True:
        errores.append("terminos")
    if r.mac and not MAC_RE.match(r.mac):
        errores.append("mac")
    if r.ap_mac and not MAC_RE.match(r.ap_mac):
        r.ap_mac = ""
    return r, errores
