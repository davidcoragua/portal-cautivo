<!--
  Propiedad: Asociación Civil Castillo de Chancay
  Ruc: 20601172420
  Desarrollado por: David Coragua
  Versión: V1.0
-->
# servidor/

Código Python del portal WiFi «El Rey Invita» y del panel administrativo. Usa solo la librería estándar.

```bash
python -m servidor                     # inicia el portal (puerto 80) y el panel (puerto 8088)
python -m servidor crear-admin CH0347 "Nombre Apellido" soporte
```

## Cómo fluye una petición

```
Navegador ──► servidor_web.py ──┬──► registro_visitantes.py ──► validacion_formulario.py
                                │                              ├──► acceso_datos.py ──► BD_CH_PortalCautivo
                                │                              └──► conexion_unifi.py ──► consola UniFi
                                └──► panel/rutas_panel.py ──► autenticacion · gestion_usuarios · metricas
                                                               └──► acceso_datos.py
seguridad.py: contraseñas, sesiones, límites de intentos, cabeceras HTTP y log seguro (lo usan todos)
```

## Archivos

| Archivo | Qué hace |
|---|---|
| `__main__.py` | Arranque y comando `crear-admin` |
| `configuracion.py` | Lee `.env`: puertos, rutas, UniFi, HTTPS del panel, tiempos de sesión |
| `servidor_web.py` | Servidor web: atiende el portal y el panel en puertos separados, sirve los archivos, escribe el log |
| `registro_visitantes.py` | Alta de un visitante: valida, guarda en la base y autoriza su dispositivo en UniFi |
| `validacion_formulario.py` | Reglas de cada campo del formulario (nombres, documento, correo, celular, procedencia, MAC) |
| `conexion_unifi.py` | Conexión con la consola UniFi (UniFi OS y controlador clásico) |
| `acceso_datos.py` | Lectura y escritura en `BD_CH_PortalCautivo` y exportación a Excel |
| `seguridad.py` | Controles OWASP compartidos: hash de contraseñas, tokens, bloqueo por intentos, cabeceras, log seguro |
| `panel/rutas_panel.py` | Direcciones `/admin/...`: páginas, archivos y API del panel, con control de acceso |
| `panel/autenticacion.py` | Ingreso, sesiones (inactividad y duración máxima) y cambio de contraseña |
| `panel/gestion_usuarios.py` | Cuentas de colaboradores por área y registro de auditoría |
| `panel/metricas.py` | Datos del resumen ejecutivo, clientes y antenas WiFi |

Los controles de seguridad de cada archivo están documentados en [docs/seguridad-owasp.md](../docs/seguridad-owasp.md).
