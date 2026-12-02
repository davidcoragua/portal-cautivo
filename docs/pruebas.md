<!--
  Propiedad: Asociación Civil Castillo de Chancay
  Ruc: 20601172420
  Desarrollado por: David Coragua
  Versión: V1.0
-->
# Pruebas

## Probar en tu computadora (sin UniFi)

Si arrancas el servidor **sin `UNIFI_URL`**, queda en **modo demo**:
- El portal funciona completo.
- Los registros se guardan en la base de datos con `estado = 'demo'`.
- No se autoriza a nadie en la red.

En la carpeta del proyecto (PowerShell):

```powershell
$env:PORT="5500"; $env:ADMIN_PASS="una-clave-de-prueba-10"; python -m servidor
```

Luego abre:
- **Portal:** `http://localhost:5500/guest/s/default/?id=11:22:33:44:55:66&ap=f0:9f:c2:00:00:01&url=http://example.com/`
- **Panel:** `http://localhost:8088/admin` (usuario `admin` y la clave que pusiste en `ADMIN_PASS`)

Los parámetros `id` (MAC del visitante) y `ap` (MAC de la antena) son los que agrega UniFi en producción. Al
probar a mano puedes poner cualquier MAC válida.

Para no mezclar las pruebas con la base real, usa una base aparte:

```powershell
$env:DB_PATH="datos/pruebas.db"
```

## Probar con UniFi

Completa `UNIFI_URL`, `UNIFI_USER` y `UNIFI_PASS` en `.env` y arranca con `python -m servidor`. Debe mostrar
`✔ Conectado a UniFi`. Conéctate con un celular a la red **«El Rey Invita»**: UniFi te llevará al portal y, al completar el
formulario, tendrás internet.
