# servidor/

Código Python del portal WiFi y del panel administrativo. Usa solo la librería estándar.

```bash
python -m servidor                     # inicia el portal (puerto 80) y el panel (puerto 8088)
python -m servidor crear-admin CH0347 "Nombre Apellido" soporte
```

| Archivo | Qué hace |
|---|---|
| `__main__.py` | Arranque y comando `crear-admin` |
| `servidor_http.py` | Servidor web: portal WiFi, API de registro y panel, en puertos separados |
| `panel_admin.py` | Login, sesiones, permisos por área, métricas, antenas, clientes y auditoría |
| `unifi.py` | Autoriza a los visitantes en la consola UniFi (UniFi OS y controlador clásico) |
| `base_datos.py` | Acceso a BD_CH_PortalCautivo, migraciones automáticas y exportación a Excel |
| `validacion.py` | Reglas del formulario: nombres, documento, correo, celular y procedencia |
| `config.py` | Lee `.env` y las variables de entorno |
