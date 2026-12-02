<!--
  Propiedad: Asociación Civil Castillo de Chancay
  Ruc: 20601172420
  Desarrollado por: David Coragua
  Versión: V1.0
-->
# Seguridad: OWASP Top 10 aplicado al Portal Cautivo

**Sistema:** Portal Cautivo WiFi «El Rey Invita» y panel administrativo (Python + SQLite `BD_CH_PortalCautivo`).
**Referencia:** OWASP Top 10 (2017), temas 1 al 15 del curso de Seguridad de Aplicaciones.
**Alcance:** este documento describe los controles **ya aplicados** en el código y lo que queda pendiente de configurar en el servidor.

## Resumen

| Riesgo | Control principal | Dónde | Estado |
|---|---|---|---|
| A1 Inyección | Consultas parametrizadas, validación con listas blancas, log sin saltos de línea, Excel sin fórmulas | `acceso_datos.py`, `validacion_formulario.py`, `panel/metricas.py`, `seguridad.py` | Aplicado |
| A2 Autenticación | PBKDF2-SHA256 (600 000), bloqueo tras 5 intentos, cierre por inactividad, token nuevo en cada ingreso | `seguridad.py`, `panel/autenticacion.py` | Aplicado |
| A3 Datos sensibles | HTTPS opcional en el panel, cookie `Secure`/`HttpOnly`, sin caché, logs sin datos personales | `servidor_web.py`, `panel/rutas_panel.py`, `registro_visitantes.py` | Aplicado (HTTPS: configurar certificado) |
| A4 XXE | No se procesa XML: solo JSON | — | No aplica |
| A5 Control de acceso | Permisos por área en el servidor, puertos separados, CSRF, sin rutas `../` | `panel/rutas_panel.py`, `servidor_web.py` | Aplicado |
| A6 Configuración | Cabeceras de seguridad, servidor sin versión, errores genéricos, contraseña inicial obligatoria | `seguridad.py`, `servidor_web.py`, `panel/gestion_usuarios.py` | Aplicado |
| A7 XSS | Escape de todo dato en pantalla, CSP sin scripts en línea | `web/panel-admin/panel.js`, `seguridad.py` | Aplicado |
| A8 Deserialización | Solo objetos JSON con tamaño máximo; nunca `pickle` | `servidor_web.py`, `panel/rutas_panel.py` | Aplicado |
| A9 Componentes vulnerables | Sin librerías de terceros ni CDN; solo Python estándar | Todo el proyecto | Aplicado |
| A10 Registro y monitoreo | Log en archivo rotativo, auditoría de ingresos, fallos, bloqueos, denegaciones y exportaciones | `servidor_web.py`, `panel/gestion_usuarios.py` | Aplicado |

---

## Tema 1 · Seguridad en el ciclo de vida (S-SDLC)

| Fase | Qué se hizo |
|---|---|
| Requisitos | Solo dos áreas acceden al panel (Soporte, Redes y Telecomunicaciones / Área Comercial); los datos de visitantes se tratan según la Ley N.° 29733. |
| Diseño | Portal y panel en **puertos separados**; la seguridad está concentrada en `servidor/seguridad.py`, y cada capa (rutas, lógica, datos) en su propio módulo. |
| Codificación | Consultas parametrizadas, validación en el servidor (no solo en el navegador) y ninguna dependencia externa. |
| Pruebas | Pruebas dinámicas por cada riesgo (ver Tema 14). |
| Despliegue | Lista de verificación al final de este documento. |

**Defensa en profundidad:** el formulario valida en el navegador **y** en el servidor, la base valida con `CHECK` y claves foráneas, y el panel exige sesión, área y protección CSRF.

## Tema 2 · OWASP Top 10

Este documento usa el **OWASP Top 10 2017** como lista de revisión. Cada riesgo tiene su sección, con dónde está el control en el código y su estado.

## Tema 3 · A1 Inyección

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `acceso_datos.py`, `panel/*.py` | Todas las sentencias SQL usan parámetros `?`. Los fragmentos fijos (filtro de fechas, ORDER BY) son constantes o salen de una lista cerrada. | Correcto |
| `validacion_formulario.py` | Listas blancas: nombres solo con letras, DNI `\d{8}`, CE `\d{9,12}`, pasaporte alfanumérico, MAC con formato fijo y procedencia entre 3 valores permitidos. | Correcto |
| `panel/metricas.py` (buscador) | El texto se escapa para `LIKE` (`%`, `_`) y viaja como parámetro. | Correcto |
| `acceso_datos.py` (Excel) | Las celdas que empiezan con `= + - @` se neutralizan (inyección CSV). | Correcto |
| `seguridad.py` → `para_log()` | El texto del usuario se limpia antes de escribirlo en el log, para que nadie pueda falsificar líneas. | Correcto |
| Sistema operativo | El sistema no ejecuta comandos del sistema operativo. | No aplica |

## Tema 4 · A2 Autenticación rota

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `seguridad.py` | Contraseñas con **PBKDF2-SHA256, 600 000 iteraciones** y sal aleatoria. Nunca se guardan en texto. | Correcto |
| `seguridad.py` | Política: mínimo 10 caracteres, con letras y números, y distinta del código de colaborador. | Correcto |
| `panel/autenticacion.py` | **Bloqueo de 15 minutos tras 5 intentos fallidos**, por IP y por código de colaborador. | Correcto |
| `panel/autenticacion.py` | Mismo mensaje y mismo tiempo de respuesta si el usuario no existe (sin enumeración de usuarios). | Correcto |
| `panel/autenticacion.py` | **Token nuevo en cada ingreso** (evita la fijación de sesión). En la base solo se guarda su SHA-256. | Correcto |
| `panel/autenticacion.py` | La sesión se **cierra tras 30 minutos sin uso** (`ADMIN_IDLE_MINUTES`) y, como máximo, a las 12 horas. | Correcto |
| `panel/gestion_usuarios.py` | Las contraseñas temporales obligan a crear una propia en el primer ingreso. Al cambiarla, se cierran las otras sesiones. | Correcto |
| `panel/gestion_usuarios.py` | La cuenta inicial no se crea si `ADMIN_PASS` no cumple la política. | Correcto |

## Tema 5 · A3 Exposición de datos sensibles

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `servidor_web.py` | **HTTPS para el panel** (TLS 1.2 o superior) con `ADMIN_TLS_CERT` y `ADMIN_TLS_KEY`, más cabecera HSTS. | Aplicado: falta instalar el certificado |
| `panel/rutas_panel.py` | Cookie de sesión `HttpOnly`, `SameSite=Strict` y `Secure` cuando hay HTTPS. | Correcto |
| `servidor_web.py` | Las respuestas con datos personales llevan `Cache-Control: no-store`. | Correcto |
| `registro_visitantes.py` | El log **no guarda nombres, documentos ni correos**: solo el número de visita y la MAC. | Correcto |
| `.gitignore` | La base de datos (`datos/`) y el `.env` con contraseñas **nunca** se suben al repositorio. | Correcto |
| `conexion_unifi.py` | Por defecto no se verifica el certificado de UniFi, que suele ser autofirmado. Usar solo dentro de la red interna. | Mejorar: certificado válido en UniFi y `UNIFI_INSECURE=false` |
| Servidor | La base de datos guarda datos personales sin cifrar en disco. | Mejorar: proteger el equipo y respaldar cifrado |

## Tema 6 · A4 Entidades externas XML (XXE)

El sistema **no procesa XML**: la comunicación con el navegador y con UniFi es solo JSON. **No aplica.**

## Tema 7 · A5 Control de acceso roto

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `servidor_web.py` | El panel vive en **otro puerto**; en el puerto del WiFi, `/admin` responde 404. | Correcto |
| `panel/rutas_panel.py` | Toda la API exige sesión. Gestionar usuarios y antenas es **solo del área de Soporte**, y la validación está en el servidor. | Correcto |
| `panel/rutas_panel.py` | Con una contraseña temporal solo se permite cambiarla. | Correcto |
| `panel/rutas_panel.py` | **Protección CSRF:** las acciones POST exigen una cabecera propia y la cookie es `SameSite=Strict`. | Correcto |
| `panel/rutas_panel.py` | Cada acceso denegado queda en la auditoría (`acceso_denegado`). | Correcto |
| `servidor_web.py` | Los archivos estáticos nunca salen de su carpeta (se bloquean `../` y `%2e%2e`). | Correcto |
| `panel/gestion_usuarios.py` | Nadie puede desactivarse ni quitarse el área a sí mismo, y siempre queda una cuenta de Soporte activa. | Correcto |

## Tema 8 · A6 Configuración de seguridad incorrecta

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `seguridad.py` | Cabeceras en todas las respuestas: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`. En las páginas, además, la **CSP**. | Correcto |
| `servidor_web.py` | La cabecera `Server` no revela el programa ni su versión. | Correcto |
| `servidor_web.py` | Los errores muestran un mensaje genérico; el detalle va solo al log. | Correcto |
| `servidor_web.py` | Las conexiones inactivas se cortan a los 30 segundos. | Correcto |
| `.env.example` | La configuración sensible vive en `.env`, fuera del código. El arranque advierte si el panel no usa HTTPS o si no se verifica UniFi. | Correcto |

## Tema 9 · A7 Cross-Site Scripting (XSS)

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `web/panel-admin/panel.js`, `graficos.js` | Todo dato que llega de la base se escapa (`esc()`) antes de mostrarse. | Correcto |
| `web/portal-wifi/js/app.js` | Se usa `textContent` en lugar de `innerHTML` para los datos. | Correcto |
| `seguridad.py` (CSP) | `script-src 'self'`: el navegador no ejecuta scripts en línea ni de otros sitios. | Correcto |
| Prueba | Una antena llamada `<script>alert(1)</script>` se guarda y se muestra como texto. | Verificado |

## Tema 10 · A8 Deserialización insegura

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `servidor_web.py`, `panel/rutas_panel.py` | Solo se aceptan **objetos JSON**, con tamaño máximo (16 KB en el portal, 4 KB en el panel). Nunca se usa `pickle` ni se deserializan objetos de Python. | Correcto |

## Tema 11 · A9 Componentes con vulnerabilidades conocidas

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| Todo el proyecto | **Cero dependencias externas:** solo la biblioteca estándar de Python, sin `pip` ni CDN, y los gráficos están hechos a mano. | Correcto |
| Servidor | Usar Python 3.10 o superior, con soporte vigente, y mantenerlo actualizado. Revisar el firmware de UniFi. | Pendiente en cada servidor |

## Tema 12 · A10 Registro y monitoreo insuficientes

| Dónde | Qué se aplicó | Estado |
|---|---|---|
| `servidor_web.py` | Log en archivo **`datos/logs/portal.log`**, rotativo: 5 archivos de 2 MB. | Correcto |
| `panel/gestion_usuarios.py` | Auditoría en la base (`TB_CH_PR_CHBD001_AUDITORIA`): ingresos, fallos, bloqueos, accesos denegados, cambios de cuentas y antenas, y descargas de Excel, con fecha e IP. Se consulta en el panel, en *Usuarios*. | Correcto |
| `registro_visitantes.py` | Se registra cada abuso del formulario (más de 8 envíos por minuto desde una IP). | Correcto |

## Tema 13 · Análisis estático

Se revisó el código buscando consultas armadas con texto del usuario, imports y funciones sin uso, secretos en el
repositorio y estilos sin uso. Para las próximas versiones se recomienda pasar **Bandit** (`bandit -r servidor`) o
**SonarQube** antes de cada entrega.

## Tema 14 · Análisis dinámico

Con el servidor en ejecución se ejecutaron **34 pruebas de seguridad**, todas superadas:

| Riesgo | Qué se probó |
|---|---|
| A1 | Inyección SQL en el formulario y en el buscador; inyección de líneas en el log. |
| A2 | Bloqueo tras 5 intentos; mensaje igual con usuario inexistente; hash PBKDF2; token guardado como hash; caducidad por inactividad. |
| A3 | Sin caché en datos personales; log sin nombres ni correos. Con certificado: HTTPS, cookie `Secure`, HSTS y rechazo de TLS 1.1. |
| A5 | Panel inaccesible desde el WiFi; API sin sesión; CSRF; área Comercial sin acceso a usuarios; recorrido de carpetas. |
| A6/A7 | CSP, anti-clickjacking, servidor sin versión; texto con `<script>` mostrado como texto. |
| A8 | Cuerpo vacío, JSON que no es objeto y cuerpo demasiado grande. |
| A10 | Log en archivo y auditoría con todos los tipos de evento. |

Se recomienda complementar con un escaneo de **OWASP ZAP** contra `http://<servidor>/` y `https://<servidor>:8088/admin`.

## Tema 15 · Documentación

- Este documento: controles por riesgo y su estado.
- [instalacion.md](instalacion.md): configuración segura del servidor, puertos y HTTPS.
- [panel-administrativo.md](panel-administrativo.md): áreas, cuentas y permisos.
- [../base-de-datos/README.md](../base-de-datos/README.md): estructura y nomenclatura de la base.

## Lista de verificación para poner en producción

- [ ] `.env` creado con contraseñas reales (`UNIFI_PASS`, `ADMIN_PASS` de al menos 10 caracteres con letras y números).
- [ ] Certificado instalado en el panel (`ADMIN_TLS_CERT` y `ADMIN_TLS_KEY`); el panel se abre con `https://`.
- [ ] Firewall: puerto 80 abierto a la red de invitados «El Rey Invita»; puerto 8088 **solo** para la red de oficina.
- [ ] Usuario de UniFi exclusivo para el portal, local y con permisos mínimos.
- [ ] Cuentas personales para cada colaborador. La cuenta inicial cambia su contraseña.
- [ ] Respaldo periódico y protegido de `datos/BD_CH_PortalCautivo.db`.
- [ ] Revisión mensual de `datos/logs/portal.log` y de la auditoría del panel.
