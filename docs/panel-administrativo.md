<!--
  Propiedad: Asociación Civil Castillo de Chancay
  Ruc: 20601172420
  Desarrollado por: David Coragua
  Versión: V1.0
-->
# Panel administrativo

Dirección: **`https://<IP-del-servidor>:8088/admin`** (o `http://` si aún no tiene certificado). Se ingresa con el **código de colaborador** y la contraseña.

El panel tiene su propio puerto. En el puerto del WiFi (80) la ruta `/admin` no existe, así que los visitantes no
pueden ni siquiera ver la pantalla de ingreso.

## Secciones

| Sección | Qué muestra |
|---|---|
| **Resumen ejecutivo** | Indicadores comparados con el periodo anterior (conexiones, clientes únicos, clientes nuevos y % que acepta promociones), visitas por día, procedencia, horas pico, días de la semana, top 10 procedencias, antenas, dispositivos, fidelización y actividad reciente |
| **Antenas WiFi** | Ranking de antenas, participación, evolución diaria, mapa de calor antena × hora y gestión de nombres |
| **Clientes** | Buscador por nombre, documento, correo o celular, con filtros. Cada cliente tiene una ficha con su historial y sus consentimientos. |
| **Usuarios** | Solo para Soporte: cuentas de colaboradores y registro de actividad |

Todas las secciones se filtran por periodo (Hoy, 7, 30 o 90 días, o un rango de fechas). El botón **Excel** descarga
las visitas del periodo elegido.

## Áreas con acceso

| Área | Puede |
|---|---|
| **Soporte, Redes y Telecomunicaciones** | Todo. Además gestiona antenas, crea y desactiva cuentas, restablece contraseñas y revisa la auditoría. |
| **Área Comercial** | Resumen, antenas (solo consulta), clientes y descarga del Excel para campañas |

Los permisos se validan en el servidor, no solo ocultando botones en la pantalla.

## Cuentas de colaboradores

**Primera cuenta:** se crea sola al arrancar si la base no tiene ninguna, con `ADMIN_USER` y `ADMIN_PASS` del `.env`.
Pertenece al área de Soporte.

**Crear una cuenta (desde el panel, con una cuenta de Soporte):**
1. Ve a *Usuarios → Nuevo colaborador*.
2. Completa el código (ej. `CH0347`), el nombre y el área, y genera una contraseña temporal.
3. Entrégale la contraseña en persona. En su primer ingreso el sistema le obliga a crear una propia.

**Desde la terminal:**

```bash
python -m servidor crear-admin CH0347 "Luis Coragua" soporte
```

```bash
python -m servidor crear-admin CH0512 "María Torres" comercial
```

En la sección *Usuarios* también puedes restablecer contraseñas, desactivar la cuenta de quien deja el castillo
(su historial se conserva) y cambiar el área de un colaborador.

## Seguridad

- Contraseñas cifradas con PBKDF2-SHA256: mínimo 10 caracteres, con letras y números.
- La sesión se cierra tras **30 minutos sin uso** (`ADMIN_IDLE_MINUTES`) y, como máximo, a las 12 horas. La cookie es `HttpOnly`, `SameSite=Strict` y `Secure` con HTTPS.
- Tras 5 intentos fallidos, el acceso se bloquea 15 minutos.
- Protección CSRF y cabeceras contra clickjacking.
- Siempre queda al menos una cuenta activa de Soporte: nadie puede desactivarse ni quitarse el área a sí mismo.
- Queda registro de auditoría: ingresos, intentos fallidos, bloqueos, accesos denegados, cambios de cuentas y antenas, y descargas de Excel, con fecha e IP.
- Detalle completo por riesgo OWASP: [seguridad-owasp.md](seguridad-owasp.md).
