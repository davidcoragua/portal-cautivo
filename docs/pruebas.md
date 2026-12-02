# Pruebas

## Probar sin una consola UniFi real

Abre dos terminales en la carpeta del proyecto.

**Terminal 1:** UniFi simulado (usuario `portal`, clave `prueba123`, solo para pruebas):

```bash
python herramientas/mock_unifi.py
```

**Terminal 2:** el portal conectado al simulador (PowerShell):

```powershell
$env:PORT="5500"; $env:UNIFI_URL="http://127.0.0.1:8443"; $env:UNIFI_USER="portal"; $env:UNIFI_PASS="prueba123"; python -m servidor
```

Luego abre:
- **Portal:** `http://localhost:5500/guest/s/default/?id=11:22:33:44:55:66&ap=f0:9f:c2:00:00:01&url=http://example.com/`
- **Panel:** `http://localhost:8088/admin`

Sin `UNIFI_URL` el servidor queda en **modo demo**: guarda los registros con `estado = 'demo'`, pero no autoriza a nadie.

## Datos de demostración

Para ver el panel con datos ficticios (700 clientes y unas 1000 visitas en las 5 antenas) sin tocar la base real:

```bash
python herramientas/datos_demo.py
```

Crea `data/demo.db`. Para arrancar con esa base (PowerShell):

```powershell
$env:PORT="5500"; $env:DB_PATH="data/demo.db"; $env:ADMIN_PASS="una-clave-de-prueba"; python -m servidor
```

La herramienta se niega a escribir sobre la base real (`BD_CH_PortalCautivo.db`).
