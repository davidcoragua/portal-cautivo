<!--
  Propiedad: Asociación Civil Castillo de Chancay
  Ruc: 20601172420
  Desarrollado por: David Coragua
  Versión: V1.0
-->
# Instalación

## 1. Preparar el servidor

Necesitas:
- Una PC o mini-PC en la misma red que la consola UniFi, con **IP fija**.
- **Python 3.10 o superior**.

En la carpeta del proyecto:

```bash
copy .env.example .env
```

Edita `.env`. Todas las opciones están explicadas dentro del archivo:

| Variable | Qué poner |
|---|---|
| `UNIFI_URL` | UniFi OS (UDM, UDR, UCG, Cloud Key Gen2+): `https://192.168.1.1` · Controlador clásico: `https://IP:8443` |
| `UNIFI_USER` / `UNIFI_PASS` | Un usuario **local** de UniFi creado solo para el portal (ver paso 3) |
| `UNIFI_SITE` | Id del sitio; casi siempre `default` |
| `GUEST_MINUTES` | Duración del acceso de cada visitante (240 = 4 horas) |
| `ADMIN_USER` / `ADMIN_PASS` | Tu código de colaborador y contraseña para la primera cuenta del panel |
| `ADMIN_PORT` | Puerto del panel administrativo (por defecto 8088) |

Arranca el servidor:

```bash
python -m servidor
```

Debe mostrar:

```
🏰 Portal cautivo (WiFi): http://localhost:80/  ·  BD: data\BD_CH_PortalCautivo.db
🔐 Panel administrativo:   https://localhost:8088/admin
✔ Conectado a UniFi (UniFi OS) · sitio "default"
```

La base de datos `datos/BD_CH_PortalCautivo.db` y el log `datos/logs/portal.log` se crean solos la primera vez.

## 2. Puertos y firewall

| Puerto | Para | Quién debe poder entrar |
|---|---|---|
| 80 | Portal WiFi. UniFi siempre envía a los visitantes a este puerto. | Red de invitados |
| 8088 | Panel administrativo | Solo la red de oficina |

En Windows, ábrelos en el firewall (cambia `192.168.10.0/24` por la red de tu oficina):

```bash
netsh advfirewall firewall add rule name="Portal Castillo" dir=in action=allow protocol=TCP localport=80
```

```bash
netsh advfirewall firewall add rule name="Panel Castillo" dir=in action=allow protocol=TCP localport=8088 remoteip=192.168.10.0/24
```

Si un puerto está ocupado por otro programa, el servidor lo indica al arrancar. Elige otro en `.env`.

## 3. HTTPS para el panel (recomendado)

El panel maneja contraseñas y datos personales, así que conviene cifrarlo (OWASP A3). Necesitas un certificado y
su llave privada en formato `.pem`, emitidos por el área de Sistemas o generados para la IP del servidor. Agrega en `.env`:

```
ADMIN_TLS_CERT=C:/certificados/panel.pem
ADMIN_TLS_KEY=C:/certificados/panel-llave.pem
```

Al reiniciar, el panel queda en `https://<IP-del-servidor>:8088/admin`: la cookie de sesión viaja solo cifrada y el
navegador recuerda usar siempre HTTPS (HSTS). Si falta el certificado, el servidor avisa al arrancar.

El portal WiFi (puerto 80) se mantiene en HTTP: los celulares solo detectan el portal cautivo con HTTP.

## 4. Arranque automático

Para que el portal arranque solo al encender el equipo:
- **Windows:** instálalo como servicio con [NSSM](https://nssm.cc). El programa es `python`, los argumentos `-m servidor` y la carpeta de inicio es la del proyecto.
- **Linux:** crea un servicio de systemd que ejecute `python -m servidor` en la carpeta del proyecto.

## 5. Configurar UniFi

Los nombres de los menús son los de UniFi Network 8.x y 9.x.

1. **Usuario del portal:** en *Admins & Users → Crear*, con **solo acceso local**, sin 2FA y permiso *Site Admin* en Network.
2. **Red de invitados:** en *Settings → WiFi*, crea o elige la red **«El Rey Invita»** (nombre visible para los clientes) y activa **Hotspot Portal**.
3. **Portal externo:** en **Hotspot Manager**, elige *Authentication* **External Portal Server** e ingresa la IP fija del servidor.
4. **Pre-Authorization Allowances:** si el portal no carga, agrega ahí la IP del servidor.

## 6. Nombrar las antenas

Cada antena se registra sola la primera vez que alguien se conecta por ella. Entra al panel con una cuenta de
Soporte, ve a **Antenas WiFi → Gestionar antenas** y ponle a cada MAC su nombre y zona
(Explanada, Piscina Norte, Piscina Sur, Hotel Camelot, Perla…). La MAC de cada antena aparece en *UniFi → Devices*.

## 7. Fotos de fondo en 4K

Las fotos del portal están en `web/portal-wifi/assets/img/4k/`. Para cambiarlas, reemplaza los archivos usando
los mismos nombres: `castillo.jpg`, `barco-atardecer.jpg`, `torre-reloj.jpg`, `barco-mar.jpg`, `salon-frescos.jpg`
y `entrada.jpg`. Recomendado: JPG de 3840 px en su lado mayor, con calidad del 75 al 80 % (entre 0,6 y 1,5 MB cada una).
Si falta alguna, el portal usa la versión liviana de `web/portal-wifi/assets/img/`.
