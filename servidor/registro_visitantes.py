# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Alta de visitantes desde el portal WiFi «El Rey Invita»: valida, guarda y autoriza en UniFi.

Controles OWASP:
  · A1: los datos se validan con listas blancas (validacion_formulario.py) y se guardan con parámetros.
  · A3: el log no guarda datos personales (solo el número de visita y la MAC del dispositivo).
  · A10: se registra en el log cada abuso del formulario (demasiados intentos desde una IP).
"""
from __future__ import annotations

import logging

from .conexion_unifi import UniFiError
from .seguridad import LimiteIntentos
from .validacion_formulario import validar

log = logging.getLogger("portal.registro")

INTENTOS_POR_MINUTO = 8


class RegistroVisitantes:
    def __init__(self, bd, unifi, cfg):
        self.bd, self.unifi, self.cfg = bd, unifi, cfg
        self.limite = LimiteIntentos(INTENTOS_POR_MINUTO, 60)

    def registrar(self, datos: dict, ip: str, user_agent: str) -> tuple[int, dict]:
        """Devuelve (código HTTP, respuesta JSON)."""
        if self.limite.segundos_de_espera(ip):
            log.warning("⚠ Demasiados registros desde %s: se rechaza temporalmente", ip)
            return 429, {"ok": False, "error": "Demasiados intentos. Espera un minuto, noble viajero."}
        self.limite.registrar(ip)

        r, errores = validar(datos)
        if errores:
            return 422, {"ok": False, "error": "Revisa los datos ingresados.", "campos": errores}
        if self.unifi and not r.mac:
            return 400, {"ok": False, "error": "No detectamos tu dispositivo. Conéctate a la red «El Rey Invita» "
                                                 "y vuelve a abrir esta página."}
        cfg = self.cfg
        # 1) Guardar (aunque UniFi falle, el registro queda)
        visita_id = self.bd.registrar_visita(r, ip=ip, user_agent=user_agent, sitio=self.unifi.sitio if self.unifi else "",
                                             minutos=cfg.minutos_invitado, version_terminos=cfg.version_terminos)
        # 2) Autorizar el dispositivo en UniFi
        if not self.unifi:
            self.bd.marcar_visita(visita_id, "demo")
            log.info("[modo demo] Visita %s registrada (sin autorizar en UniFi)", visita_id)
            return 200, {"ok": True, "minutos": cfg.minutos_invitado}
        try:
            self.unifi.autorizar_invitado(r.mac, cfg.minutos_invitado, r.ap_mac, cfg.subida_kbps, cfg.bajada_kbps, cfg.cuota_mb)
        except UniFiError as e:
            self.bd.marcar_visita(visita_id, "error", error=str(e))
            log.error("✖ Visita %s: UniFi no autorizó %s (%s)", visita_id, r.mac, e)
            return 502, {"ok": False, "error": "El puente se atascó al abrir el acceso. Inténtalo de nuevo en unos segundos."}
        self.bd.marcar_visita(visita_id, "autorizado", minutos=cfg.minutos_invitado)
        log.info("✔ Visita %s: %s autorizado por %s min", visita_id, r.mac, cfg.minutos_invitado)
        return 200, {"ok": True, "minutos": cfg.minutos_invitado}
