# Base de datos

| Dato | Valor |
|---|---|
| Nombre | **BD_CH_PortalCautivo** |
| Código | **CHBD001** |
| Motor | SQLite 3, incluido en Python |
| Archivo | `data/BD_CH_PortalCautivo.db` (se crea solo al iniciar el servidor) |
| Esquema | [`BD_CH_PortalCautivo.sql`](BD_CH_PortalCautivo.sql) |

## Estándar de nomenclatura

| Elemento | Regla | Ejemplo |
|---|---|---|
| Base de datos | `BD_CH_<Nombre>` | `BD_CH_PortalCautivo` |
| Tablas | `TB_CH_PR_<CODBD>_<NOMBRETABLA>`: nombre en singular y MAYÚSCULAS | `TB_CH_PR_CHBD001_VISITA` |
| Vistas | `VW_CH_PR_<CODBD>_<NOMBREVISTA>` | `VW_CH_PR_CHBD001_REGISTRO_VISITA` |
| Clave primaria | `PK_<CODBD>_<TABLA>`; la columna siempre se llama `id` | `PK_CHBD001_VISITA` |
| Clave foránea | `FK_<CODBD>_<TABLA>_<REFERENCIA>`; la columna se llama `<entidad>_id` | `FK_CHBD001_VISITA_PUNTO_ACCESO` (`punto_acceso_id`) |
| Única / validación | `UQ_<CODBD>_<TABLA>_<DETALLE>`, `CK_<CODBD>_<TABLA>_<COLUMNA>` | `UQ_CHBD001_VISITANTE_DOCUMENTO` |
| Índices | `IX_<CODBD>_<TABLA>_<COLUMNA>` | `IX_CHBD001_VISITA_INICIO_EN` |
| Columnas | `snake_case` sin tildes; fechas en UTC con sufijo `_en`; booleanos `0`/`1` con prefijo `es_`, `acepta_` o `debe_` | `inicio_en`, `es_activo` |

Las horas se guardan en UTC. Los reportes las muestran en hora de Lima (UTC−5).

## Tablas

| # | Tabla | Módulo | Descripción |
|---|---|---|---|
| 1 | `TB_CH_PR_CHBD001_VISITANTE` | Portal | Persona registrada, una por documento |
| 2 | `TB_CH_PR_CHBD001_PUNTO_ACCESO` | Portal | Antenas WiFi (Explanada, Piscina Norte, Piscina Sur, Hotel Camelot, Perla) |
| 3 | `TB_CH_PR_CHBD001_DISPOSITIVO` | Portal | Celulares y laptops por MAC |
| 4 | `TB_CH_PR_CHBD001_VISITA` | Portal | Cada conexión al WiFi |
| 5 | `TB_CH_PR_CHBD001_CONSENTIMIENTO` | Portal | Autorizaciones de la Ley N.° 29733 |
| 6 | `TB_CH_PR_CHBD001_USUARIO` | Panel | Colaboradores con acceso (Soporte / Comercial) |
| 7 | `TB_CH_PR_CHBD001_SESION` | Panel | Sesiones abiertas |
| 8 | `TB_CH_PR_CHBD001_AUDITORIA` | Panel | Registro de actividad |
| — | `VW_CH_PR_CHBD001_REGISTRO_VISITA` | Vista | Una fila por visita (Excel y reportes) |

## Diagrama

En el diagrama se omite el prefijo `TB_CH_PR_CHBD001_` para que se lea mejor.

```mermaid
erDiagram
    VISITANTE ||--o{ DISPOSITIVO : "usa"
    VISITANTE ||--o{ VISITA : "realiza"
    VISITANTE ||--o{ CONSENTIMIENTO : "otorga"
    DISPOSITIVO |o--o{ VISITA : "se conecta en"
    PUNTO_ACCESO |o--o{ VISITA : "atiende"
    VISITA |o--o{ CONSENTIMIENTO : "registra"
    USUARIO ||--o{ SESION : "abre"
    USUARIO |o--o{ AUDITORIA : "genera"

    VISITANTE {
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
    PUNTO_ACCESO {
        int id PK
        text mac UK
        text nombre "Explanada, Perla..."
        text zona
        text sitio
        text creado_en
    }
    DISPOSITIVO {
        int id PK
        text mac UK
        int visitante_id FK
        text primera_conexion_en
        text ultima_conexion_en
    }
    VISITA {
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
    CONSENTIMIENTO {
        int id PK
        int visitante_id FK
        int visita_id FK
        text tipo "terminos promociones"
        int es_aceptado
        text version_terminos
        text registrado_en
    }
    USUARIO {
        int id PK
        text codigo UK "CH0347"
        text nombre
        text clave_hash
        text rol "soporte comercial"
        int es_activo
        int debe_cambiar_clave
        text ultimo_acceso_en
    }
    SESION {
        text token_hash PK
        int usuario_id FK
        text expira_en
    }
    AUDITORIA {
        int id PK
        text registrado_en
        int usuario_id FK
        text codigo_usuario
        text accion
        text detalle
    }
```

## Diccionario de datos

### Portal de visitantes

| Tabla | Descripción | Clave única |
|---|---|---|
| `TB_CH_PR_CHBD001_VISITANTE` | Persona registrada, una por documento. Si regresa, se actualizan sus datos y suma `total_visitas`. | `tipo_documento` + `numero_documento` |
| `TB_CH_PR_CHBD001_PUNTO_ACCESO` | Antena UniFi. Se registra sola la primera vez que alguien se conecta por ella; el nombre y la zona se ponen desde el panel. | `mac` |
| `TB_CH_PR_CHBD001_DISPOSITIVO` | Celular o laptop, identificado por su MAC. | `mac` |
| `TB_CH_PR_CHBD001_VISITA` | Cada registro completado en el portal (una sesión WiFi), con la procedencia declarada y el resultado de la autorización en UniFi. | — |
| `TB_CH_PR_CHBD001_CONSENTIMIENTO` | Evidencia de la Ley N.° 29733: qué aceptó la persona, cuándo, desde qué IP y con qué versión de los términos. | — |

**Estados de `TB_CH_PR_CHBD001_VISITA.estado`:**
- `pendiente`: guardada, todavía sin respuesta de UniFi.
- `autorizado`: UniFi dio acceso.
- `error`: UniFi no respondió.
- `demo`: el servidor corre sin UniFi.

### Panel administrativo

| Tabla | Descripción |
|---|---|
| `TB_CH_PR_CHBD001_USUARIO` | Colaborador con acceso al panel. Rol `soporte` (Soporte, Redes y Telecomunicaciones, con acceso total) o `comercial` (Área Comercial). |
| `TB_CH_PR_CHBD001_SESION` | Sesión abierta. Se guarda el SHA-256 del token, nunca el token. |
| `TB_CH_PR_CHBD001_AUDITORIA` | Ingresos, intentos fallidos, cambios de cuentas y antenas, y descargas de Excel. |

### Vistas

| Vista | Uso |
|---|---|
| `VW_CH_PR_CHBD001_REGISTRO_VISITA` | Una fila por visita con datos del visitante, dispositivo y antena. La usa la exportación a Excel; también sirve para Power BI u otras herramientas de reportes. |

## Migración desde versiones anteriores

Las bases creadas con versiones anteriores **se migran solas** al iniciar el servidor:

| Versión | Nombres de tablas | Archivo |
|---|---|---|
| v1 | `visitantes`, `visitas`, `admin_usuarios`… | `data/portal.db` |
| v2 | `wifi_visitante`, `adm_usuario`… | `data/portal.db` |
| Actual | `TB_CH_PR_CHBD001_VISITANTE`… | `data/BD_CH_PortalCautivo.db` |

1. Si solo existe `data/portal.db`, sus datos se copian a `data/BD_CH_PortalCautivo.db`. El archivo anterior se conserva.
2. Antes de cambiar los nombres se guarda un respaldo completo: `data/BD_CH_PortalCautivo.respaldo-<versión>-<fecha>.db`.
3. Los datos se copian a las tablas nuevas en una sola transacción y se verifican las claves foráneas. Si algo falla, se revierte todo.
