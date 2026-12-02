<!--
  Propiedad: Asociación Civil Castillo de Chancay
  Ruc: 20601172420
  Desarrollado por: David Coragua
  Versión: V1.0
-->
# Portal Cautivo WiFi · El Castillo de Chancay

Portal de registro para la red WiFi de invitados **«El Rey Invita»** del castillo, integrado con **UniFi**, y
**panel administrativo** con métricas de visitantes, antenas y clientes.

- **Servidor:** Python, solo con la librería estándar. No hay que instalar paquetes.
- **Base de datos:** **BD_CH_PortalCautivo** (código **CHBD001**) en SQLite.
- **Pantallas:** HTML, CSS y JavaScript, sin dependencias externas. Funcionan aunque no haya internet.

## Cómo funciona

1. El visitante se conecta a la red **«El Rey Invita»** y UniFi lo envía al portal.
2. Completa el formulario: nombre, apellido, documento, correo, celular y procedencia.
3. El servidor guarda los datos y le pide a UniFi que dé acceso a ese dispositivo.
4. El área Comercial y el área de Soporte siguen todo desde el panel administrativo.

| Para | Enlace | Quién lo usa |
|---|---|---|
| Portal WiFi | `http://<IP-del-servidor>/` | Visitantes |
| Panel administrativo | `https://<IP-del-servidor>:8088/admin` | Soporte, Redes y Telecomunicaciones · Área Comercial |

## Cómo está ordenado el proyecto

```
Portal Cautivo Wifi/
├── README.md              ← estás aquí
├── .env.example           ← plantilla de configuración (copiar como .env)
│
├── servidor/              ← código Python (se ejecuta con: python -m servidor)
│   ├── __main__.py                arranque y comando crear-admin
│   ├── configuracion.py           lectura del archivo .env
│   ├── servidor_web.py            servidor web: portal y panel en puertos separados
│   ├── registro_visitantes.py     alta del visitante: valida, guarda y autoriza en UniFi
│   ├── validacion_formulario.py   reglas de cada campo del formulario
│   ├── conexion_unifi.py          conexión con la consola UniFi
│   ├── acceso_datos.py            lectura y escritura en la base de datos
│   ├── seguridad.py               controles OWASP: contraseñas, sesiones, cabeceras, log
│   └── panel/                     panel administrativo
│       ├── rutas_panel.py            direcciones /admin y control de acceso
│       ├── autenticacion.py          ingreso y sesiones
│       ├── gestion_usuarios.py       colaboradores y auditoría
│       └── metricas.py               resumen, clientes y antenas
│
├── web/                   ← pantallas (HTML, CSS y JavaScript)
│   ├── portal-wifi/          lo que ve el visitante al conectarse
│   └── panel-admin/          login y panel administrativo
│
├── base-de-datos/         ← BD_CH_PortalCautivo (CHBD001)
│   ├── BD_CH_PortalCautivo.sql   creación de tablas, índices y vista
│   └── README.md                 estándar de nombres, diagrama y diccionario
│
└── docs/                  ← guías
    ├── instalacion.md        servidor, puertos, servicio de Windows y UniFi
    ├── panel-administrativo.md   áreas, cuentas y uso del panel
    ├── seguridad-owasp.md        OWASP Top 10 aplicado (A1–A10) y lista de producción
    └── pruebas.md            cómo probar en tu computadora y con UniFi
```

La carpeta `datos/` (la base de datos con los visitantes y los logs) y el archivo `.env` (las contraseñas) se crean en cada
servidor y **no** se suben al repositorio.

## Inicio rápido

```bash
copy .env.example .env
```

Edita `.env` con los datos de tu consola UniFi y tu código de colaborador. Luego arranca:

```bash
python -m servidor
```

Debe mostrar `✔ Conectado a UniFi` y los dos enlaces (portal y panel). La guía completa está en **[docs/instalacion.md](docs/instalacion.md)**.

## Documentación

| Tema | Documento |
|---|---|
| Instalar el servidor y configurar UniFi | [docs/instalacion.md](docs/instalacion.md) |
| Usar el panel, áreas y cuentas de colaboradores | [docs/panel-administrativo.md](docs/panel-administrativo.md) |
| Probar en tu computadora y con UniFi | [docs/pruebas.md](docs/pruebas.md) |
| Base de datos: tablas, diagrama y nomenclatura | [base-de-datos/README.md](base-de-datos/README.md) |
| Seguridad: OWASP Top 10 aplicado | [docs/seguridad-owasp.md](docs/seguridad-owasp.md) |

## Seguridad y datos personales

- La base de datos contiene datos personales (Ley N.° 29733). El portal registra el consentimiento de cada visitante.
- El servidor vuelve a validar todo lo que llega del navegador. La clave de UniFi nunca llega al visitante.
- El panel tiene su propio puerto, contraseñas cifradas, bloqueo por intentos fallidos y registro de auditoría.
- Respalda periódicamente `datos/BD_CH_PortalCautivo.db`.
- Detalle de cada control OWASP (A1–A10) y lista de verificación para producción: [docs/seguridad-owasp.md](docs/seguridad-owasp.md).
