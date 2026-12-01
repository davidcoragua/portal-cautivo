# Portal Cautivo WiFi · El Castillo de Chancay

Portal de registro para la red WiFi de invitados, integrado con **UniFi** como *External Portal Server*.
El servidor está escrito en **Python, solo con la librería estándar** (no hay que instalar paquetes)
y guarda todo en una base de datos **SQLite**.

## Cómo funciona

1. El visitante se conecta a la red de invitados y UniFi lo redirige a
   `http://<IP-del-servidor>/guest/s/default/?id=<MAC>&ap=<MAC-AP>&url=<pagina>&ssid=<red>`.
2. Completa el formulario (nombre, apellido, documento, correo, celular, procedencia).
3. El servidor valida los datos, los guarda en la base de datos y le pide a UniFi (`authorize-guest`)
   que dé acceso a esa MAC por el tiempo configurado.
4. Se muestra la animación de bienvenida y luego se redirige a la página que el visitante quería abrir.

## Estructura

```
public/                 Frontend (HTML/CSS/JS): lo que ve el visitante
  assets/img/4k/        Fotos de fondo en 4K (mejoradas con IA)
portal/                 Servidor en Python
  __main__.py           Arranque:  python -m portal
  servidor.py           Servidor HTTP, rutas y archivos estáticos
  admin.py              Panel administrativo: login, sesiones y métricas
  admin_web/            Pantallas del panel (login, resumen, clientes, gráficos)
  unifi.py              Cliente de la API de UniFi (UniFi OS y controlador clásico)
  db.py                 Acceso a SQLite, transacciones y exportación a Excel
  schema.sql            Esquema de la base de datos (se crea solo)
  validacion.py         Reglas de validación del formulario
  config.py             Lee .env y variables de entorno
herramientas/
  mock_unifi.py         Controlador UniFi simulado para pruebas
  datos_demo.py         Genera data/demo.db con clientes ficticios
docs/
  base-de-datos.md      Estándar de nombres, diagrama y diccionario de datos
.env.example            Plantilla de configuración
data/portal.db          Base de datos (se crea sola; no se sube al repositorio)
```

## Base de datos

Sigue un estándar de nombres:
- Prefijo por módulo: `wifi_` para el portal, `adm_` para el panel y `vw_` para las vistas.
- Tablas en singular y `snake_case`.
- Clave primaria `id` y claves foráneas `<entidad>_id`.
- Fechas con sufijo `_en`.
- Booleanos con prefijo `es_`.

El detalle, el diagrama y el diccionario de datos están en **[docs/base-de-datos.md](docs/base-de-datos.md)**.

| Módulo | Tablas |
|---|---|
| Portal (`wifi_`) | `wifi_visitante`, `wifi_dispositivo`, `wifi_punto_acceso`, `wifi_visita`, `wifi_consentimiento` |
| Panel (`adm_`) | `adm_usuario`, `adm_sesion`, `adm_auditoria` |
| Vistas (`vw_`) | `vw_registro_visita` (una fila por visita; la usan el Excel y los reportes) |

Cada registro del portal se guarda en **una sola transacción**. Si UniFi falla, la visita queda con `estado = 'error'`
y el visitante ve un mensaje para reintentar.

Las bases creadas con la versión anterior (tablas `visitantes`, `visitas`, etc.) se migran solas al iniciar
y antes dejan un respaldo en `data/`. Para consultar la base con una herramienta visual, puedes usar
[DB Browser for SQLite](https://sqlitebrowser.org).

## 1. Preparar el servidor

Necesitas una PC o mini-PC en la misma red que UniFi, con **IP fija** y **Python 3.10 o superior**.

```bash
copy .env.example .env
```

Completa `UNIFI_URL`, `UNIFI_USER`, `UNIFI_PASS` y `ADMIN_PASS` (todas las opciones están explicadas en `.env.example`). Luego:

```bash
python -m portal
```

Debe mostrar `✔ Conectado a UniFi (UniFi OS) · sitio "default"`.

> **Puertos:** UniFi siempre envía a los invitados al puerto 80. El panel usa el 8088. En Windows, ábrelos en el firewall
> (el del panel, idealmente solo para la red de oficina):
> `netsh advfirewall firewall add rule name="Portal Castillo" dir=in action=allow protocol=TCP localport=80`
> `netsh advfirewall firewall add rule name="Panel Castillo" dir=in action=allow protocol=TCP localport=8088 remoteip=192.168.10.0/24`

Para que arranque solo al encender el equipo, instálalo como servicio
(Windows: [NSSM](https://nssm.cc) con `python -m portal` y carpeta de inicio en este proyecto; Linux: systemd).

## 2. Configurar UniFi

Los nombres de los menús son los de UniFi Network 8.x y 9.x.

1. **Usuario del portal:** *Admins & Users → Crear*, con **solo acceso local**, sin 2FA y permiso *Site Admin* en Network.
2. **Red de invitados:** *Settings → WiFi →* tu SSID de invitados *→* activa **Hotspot Portal**.
3. **Portal externo:** en **Hotspot Manager**, elige *Authentication* **External Portal Server** e ingresa la IP fija del servidor.
4. **Pre-Authorization Allowances:** si el portal no carga, agrega ahí la IP del servidor.

## 3. Panel administrativo

El portal y el panel usan **dos enlaces distintos**, cada uno en su propio puerto:

| Para | Enlace | Quién lo usa |
|---|---|---|
| Portal cautivo | `http://<IP-del-servidor>/` (puerto 80; UniFi redirige a `/guest/s/default/`) | Visitantes del WiFi |
| Panel administrativo | `http://<IP-del-servidor>:8088/admin` | Solo el personal del castillo |

En el puerto del WiFi la ruta `/admin` no existe (responde 404), y en el puerto del panel no se sirve el portal.
Para más seguridad, en el firewall o en UniFi bloquea el puerto **8088** para la red de invitados y permítelo solo desde la red de oficina.
El puerto se cambia con `ADMIN_PORT` en `.env`.

Ingresa con tu **código de colaborador** y contraseña. La pantalla de ingreso sigue el mismo diseño que el sistema de almacén del castillo.

- **Resumen ejecutivo** (filtrable por Hoy, 7, 30 o 90 días, o por fechas):
  - KPIs comparados con el periodo anterior: conexiones, clientes únicos, clientes nuevos y % que acepta promociones.
  - Gráficos: visitas por día, procedencia (local, regiones, extranjeros), horas pico, días de la semana, top 10 procedencias, zonas del castillo (por AP), dispositivos, fidelización y tipo de documento.
  - Actividad reciente.
- **Clientes**: buscador por nombre, documento, correo o celular; filtros por procedencia y promociones; orden por recientes, más visitas o nombre. Al hacer clic se abre la **ficha** con datos de contacto, historial de visitas, dispositivos y consentimientos.
- **Excel**: descarga las visitas del periodo elegido.

### Quién ingresa: dos áreas

Al panel solo ingresan dos áreas, cada una con su propia cuenta (código de colaborador + contraseña):

| Área | Puede |
|---|---|
| **Soporte, Redes y Telecomunicaciones** | Todo: resumen, antenas, clientes y Excel; además gestiona las antenas, crea y desactiva cuentas, restablece contraseñas y ve el registro de actividad. |
| **Área Comercial** | Resumen, antenas (solo consulta), clientes y descarga del Excel para campañas. No puede cambiar antenas ni cuentas. |

Los permisos se validan en el servidor, no solo ocultando botones en la pantalla.

**Crear la cuenta de un colaborador** (desde el panel, con una cuenta de Soporte): ve a *Usuarios → Nuevo colaborador* y completa código (ej. `CH0347`), nombre, área y una contraseña temporal (botón *Generar*). Entrégale la contraseña en persona: en su primer ingreso el sistema le obliga a crear una propia.

Desde *Usuarios* también puedes:
- **Restablecer la contraseña** de alguien que la olvidó: recibe una nueva temporal y se cierran sus sesiones abiertas.
- **Desactivar** la cuenta de quien deja el castillo: no podrá ingresar y se cierran sus sesiones. Sus datos y su historial se conservan.
- **Cambiar el área** de un colaborador.
- Ver el **registro de actividad**: ingresos, intentos fallidos, cuentas creadas o modificadas, cambios de antenas y descargas de Excel, con fecha e IP.

Cada colaborador cambia su propia contraseña con *Cambiar mi contraseña*, en la barra lateral.

**Primera cuenta:** se crea sola al arrancar si la base no tiene ninguna, con `ADMIN_USER` y `ADMIN_PASS` del `.env`. Pon tu código de colaborador en `ADMIN_USER`. Esa cuenta es de Soporte.
También puedes crear cuentas desde la terminal:

```bash
python -m portal crear-admin CH0347 "Luis Coragua" soporte
python -m portal crear-admin CH0512 "María Torres" comercial
```

**Seguridad:**
- Contraseñas cifradas con PBKDF2-SHA256 de mínimo 10 caracteres, con letras y números.
- Sesión en cookie `HttpOnly` y `SameSite=Strict`, que vence a las 12 horas.
- Bloqueo de 15 minutos tras 5 intentos fallidos.
- Protección CSRF y cabeceras anti-clickjacking.
- Siempre queda al menos una cuenta activa de Soporte: nadie puede desactivarse ni quitarse el área a sí mismo.

Los gráficos están hechos sin librerías externas, así que el panel funciona aunque el servidor no tenga internet.

### Datos de demostración

Para ver el panel con datos ficticios (700 clientes y unas 1000 visitas) sin tocar la base real:

```bash
python herramientas/datos_demo.py
```

Luego arranca con esa base (PowerShell):

```powershell
$env:PORT="5500"; $env:DB_PATH="data/demo.db"; $env:ADMIN_PASS="una-clave-de-prueba"; python -m portal
```

Portal: `http://localhost:5500/guest/s/default/?id=11:22:33:44:55:66` · Panel: `http://localhost:8088/admin`

## Probar sin UniFi real

Abre dos terminales en la carpeta del proyecto. En la primera:

```bash
python herramientas/mock_unifi.py
```

En la segunda (PowerShell):

```powershell
$env:PORT="5500"; $env:UNIFI_URL="http://127.0.0.1:8443"; $env:UNIFI_USER="portal"; $env:UNIFI_PASS="prueba123"; python -m portal
```

Luego abre: `http://localhost:5500/guest/s/default/?id=11:22:33:44:55:66&ap=f0:9f:c2:00:00:01&url=http://example.com/`

Sin `UNIFI_URL` el servidor queda en **modo demo**: guarda los registros con `estado = 'demo'` pero no autoriza a nadie.

## Seguridad y datos personales

- El servidor vuelve a validar todo (no confía en el navegador) y permite como máximo 8 intentos por minuto por IP.
- La clave de UniFi nunca llega al navegador del visitante.
- La base de datos contiene datos personales (Ley N.° 29733): protege el equipo, define `ADMIN_PASS` y respalda `data/portal.db`.
- `.env` y `data/` están en `.gitignore`.
