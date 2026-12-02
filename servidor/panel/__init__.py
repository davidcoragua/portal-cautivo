# Propiedad: Asociación Civil Castillo de Chancay
# Ruc: 20601172420
# Desarrollado por: David Coragua
# Versión: V1.0

"""Panel administrativo (/admin): reúne autenticación, colaboradores, auditoría y métricas."""
from __future__ import annotations

from .autenticacion import Autenticacion
from .gestion_usuarios import AREAS, CODIGO_RE, Auditoria, GestionUsuarios
from .metricas import Metricas

__all__ = ["AREAS", "CODIGO_RE", "PanelAdministrativo"]


class PanelAdministrativo:
    def __init__(self, bd, cfg):
        self.bd = bd
        self.carpeta_web = cfg.carpeta_panel
        self.con_https = cfg.panel_con_https
        self.auditoria = Auditoria(bd)
        self.usuarios = GestionUsuarios(bd, self.auditoria)
        self.autenticacion = Autenticacion(bd, self.auditoria, cfg.minutos_inactividad)
        self.metricas = Metricas(bd, self.auditoria)
