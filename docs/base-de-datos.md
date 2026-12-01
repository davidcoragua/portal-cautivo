# Base de datos

Motor: **SQLite 3**, incluido en Python. El archivo es `data/portal.db` y se crea solo al iniciar el servidor.
El esquema completo está en [`portal/schema.sql`](../portal/schema.sql).

## Estándar de nomenclatura

| Elemento | Regla | Ejemplo |
|---|---|---|
| Módulo | Prefijo `wifi_` (portal de visitantes), `adm_` (panel administrativo), `vw_` (vistas) | `wifi_visita`, `adm_usuario` |
| Tablas | Singular, `snake_case`, sin tildes ni ñ | `wifi_punto_acceso` |
| Clave primaria | Siempre `id` (entero autoincremental) | `wifi_visita.id` |
| Clave foránea | `<entidad>_id` | `wifi_visita.punto_acceso_id` |
| Fechas y horas | UTC, formato ISO-8601, sufijo `_en` | `inicio_en`, `registrado_en` |
| Booleanos | `0`/`1`, prefijo `es_`, `acepta_` o `debe_` | `es_activo`, `debe_cambiar_clave` |
| Códigos cerrados | Texto en minúsculas, validado con `CHECK` | `estado IN ('autorizado', 'error', ...)` |
| Restricciones | `pk_<tabla>`, `fk_<tabla>_<referencia>`, `uq_<tabla>_<columnas>`, `ck_<tabla>_<columna>` | `uq_wifi_visitante_documento` |
| Índices | `ix_<tabla>_<columna>` | `ix_wifi_visita_inicio_en` |

Las horas se guardan en UTC. Los reportes las muestran en hora de Lima (UTC−5).

## Diagrama

```mermaid
erDiagram
    wifi_visitante ||--o{ wifi_dispositivo : "usa"
    wifi_visitante ||--o{ wifi_visita : "realiza"
    wifi_visitante ||--o{ wifi_consentimiento : "otorga"
    wifi_dispositivo |o--o{ wifi_visita : "se conecta en"
    wifi_punto_acceso |o--o{ wifi_visita : "atiende"
    wifi_visita |o--o{ wifi_consentimiento : "registra"
    adm_usuario ||--o{ adm_sesion : "abre"
    adm_usuario |o--o{ adm_auditoria : "genera"

    wifi_visitante {
        int id PK
        text tipo_documento "DNI CE PAS"
        text numero_documento
        text nombre
        text apellido
        text correo
        text celular "E.164"
        int acepta_promociones
        int total_visitas
        text creado_en
        text actualizado_en
    }
    wifi_punto_acceso {
        int id PK
        text mac UK
        text nombre "Explanada, Perla..."
        text zona
        text sitio
        text creado_en
    }
    wifi_dispositivo {
        int id PK
        text mac UK
        int visitante_id FK
        text primera_conexion_en
        text ultima_conexion_en
    }
    wifi_visita {
        int id PK
        int visitante_id FK
        int dispositivo_id FK
        int punto_acceso_id FK
        text ssid
        text ip
        text procedencia_tipo "local region pais"
        text procedencia
        int minutos_otorgados
        text estado
        text inicio_en
        text expira_en
    }
    wifi_consentimiento {
        int id PK
        int visitante_id FK
        int visita_id FK
        text tipo "terminos promociones"
        int es_aceptado
        text version_terminos
        text registrado_en
    }
    adm_usuario {
        int id PK
        text codigo UK "CH0347"
        text nombre
        text clave_hash
        text rol "soporte comercial"
        int es_activo
        int debe_cambiar_clave
        text ultimo_acceso_en
    }
    adm_sesion {
        text token_hash PK
        int usuario_id FK
        text expira_en
    }
    adm_auditoria {
        int id PK
        text registrado_en
        int usuario_id FK
        text codigo_usuario
        text accion
        text detalle
    }
```

## Diccionario de datos

### Módulo `wifi_` (portal de visitantes)

| Tabla | Descripción | Clave única |
|---|---|---|
| `wifi_visitante` | Persona registrada, una por documento. Si regresa, se actualizan sus datos y suma `total_visitas`. | `tipo_documento` + `numero_documento` |
| `wifi_punto_acceso` | Antena UniFi. Se registra sola la primera vez que alguien se conecta por ella; el nombre y la zona se ponen desde el panel. | `mac` |
| `wifi_dispositivo` | Celular o laptop, identificado por su MAC. | `mac` |
| `wifi_visita` | Cada registro completado en el portal (una sesión WiFi), con la procedencia declarada y el resultado de la autorización en UniFi. | — |
| `wifi_consentimiento` | Evidencia de la Ley N.° 29733: qué aceptó la persona, cuándo, desde qué IP y con qué versión de los términos. | — |

**Estados de `wifi_visita.estado`:**
- `pendiente`: guardada, todavía sin respuesta de UniFi.
- `autorizado`: UniFi dio acceso.
- `error`: UniFi no respondió.
- `demo`: el servidor corre sin UniFi.

### Módulo `adm_` (panel administrativo)

| Tabla | Descripción |
|---|---|
| `adm_usuario` | Colaborador con acceso al panel. Rol `soporte` (Soporte, Redes y Telecomunicaciones, con acceso total) o `comercial` (Área Comercial). |
| `adm_sesion` | Sesión abierta. Se guarda el SHA-256 del token, nunca el token. |
| `adm_auditoria` | Ingresos, intentos fallidos, cambios de cuentas y antenas, y descargas de Excel. |

### Vistas

| Vista | Uso |
|---|---|
| `vw_registro_visita` | Una fila por visita con datos del visitante, dispositivo y antena. La usa la exportación a Excel; también sirve para Power BI u otras herramientas de reportes. |

## Migración desde la versión anterior

Las bases creadas antes de este estándar (con tablas `visitantes`, `visitas`, `admin_usuarios`, etc.) **se migran solas** al iniciar el servidor:

1. Se guarda un respaldo completo: `data/portal.respaldo-v1-<fecha>.db`.
2. Los datos se copian a las tablas nuevas y las antenas pasan a enlazarse por `punto_acceso_id` en vez de por MAC.
3. Se verifican las claves foráneas. Si algo falla, se revierte todo y la base queda como estaba.
