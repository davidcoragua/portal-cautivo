-- Propiedad: Asociación Civil Castillo de Chancay
-- Ruc: 20601172420
-- Desarrollado por: David Coragua
-- Versión: V1.0

-- =====================================================================
--  Base de datos: BD_CH_PortalCautivo          Código: CHBD001
--  Portal Cautivo WiFi · El Castillo de Chancay
--  Motor: SQLite 3 (incluido en Python). Se crea sola al iniciar el servidor.
--
--  Nomenclatura corporativa (ver base-de-datos/README.md):
--    · Tablas:        TB_CH_PR_CHBD001_<NOMBRETABLA>     (nombre en singular y MAYÚSCULAS)
--    · Vistas:        VW_CH_PR_CHBD001_<NOMBREVISTA>
--    · Restricciones: PK_ / FK_ / UQ_ / CK_  + CHBD001_<TABLA>_<DETALLE>
--    · Índices:       IX_CHBD001_<TABLA>_<COLUMNA>
--    · Columnas:      snake_case · clave primaria id · clave foránea <entidad>_id
--                     fechas en UTC (ISO-8601) con sufijo _en · booleanos 0/1 con prefijo es_ / acepta_ / debe_
-- =====================================================================

PRAGMA foreign_keys = ON;

-- =====================================================================
--  MÓDULO WIFI · datos de los visitantes
-- =====================================================================

-- Persona registrada en el portal (una por documento de identidad)
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_VISITANTE (
    id                  INTEGER NOT NULL,
    tipo_documento      TEXT    NOT NULL,          -- DNI · CE (carné de extranjería) · PAS (pasaporte)
    numero_documento    TEXT    NOT NULL,
    nombre              TEXT    NOT NULL,
    apellido            TEXT    NOT NULL,
    correo              TEXT    NOT NULL,
    celular             TEXT    NOT NULL,          -- formato E.164: +51987654321
    acepta_promociones  INTEGER NOT NULL DEFAULT 0,
    total_visitas       INTEGER NOT NULL DEFAULT 0,
    creado_en           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    actualizado_en      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT PK_CHBD001_VISITANTE PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT UQ_CHBD001_VISITANTE_DOCUMENTO UNIQUE (tipo_documento, numero_documento),
    CONSTRAINT CK_CHBD001_VISITANTE_TIPO_DOCUMENTO CHECK (tipo_documento IN ('DNI', 'CE', 'PAS')),
    CONSTRAINT CK_CHBD001_VISITANTE_ACEPTA_PROMOCIONES CHECK (acepta_promociones IN (0, 1))
);
CREATE INDEX IF NOT EXISTS IX_CHBD001_VISITANTE_CORREO ON TB_CH_PR_CHBD001_VISITANTE (correo);
CREATE INDEX IF NOT EXISTS IX_CHBD001_VISITANTE_CREADO_EN ON TB_CH_PR_CHBD001_VISITANTE (creado_en);

-- Antena (punto de acceso UniFi). Se registra sola; el nombre y la zona se ponen desde el panel.
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_PUNTO_ACCESO (
    id          INTEGER NOT NULL,
    mac         TEXT    NOT NULL,                  -- aa:bb:cc:dd:ee:ff
    nombre      TEXT,                              -- Explanada, Piscina Norte, Hotel Camelot...
    zona        TEXT,
    sitio       TEXT    NOT NULL DEFAULT 'default',
    creado_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT PK_CHBD001_PUNTO_ACCESO PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT UQ_CHBD001_PUNTO_ACCESO_MAC UNIQUE (mac)
);

-- Celular o laptop del visitante, identificado por su MAC
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_DISPOSITIVO (
    id                   INTEGER NOT NULL,
    mac                  TEXT    NOT NULL,
    visitante_id         INTEGER,
    primera_conexion_en  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ultima_conexion_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT PK_CHBD001_DISPOSITIVO PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT UQ_CHBD001_DISPOSITIVO_MAC UNIQUE (mac),
    CONSTRAINT FK_CHBD001_DISPOSITIVO_VISITANTE FOREIGN KEY (visitante_id) REFERENCES TB_CH_PR_CHBD001_VISITANTE (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS IX_CHBD001_DISPOSITIVO_VISITANTE_ID ON TB_CH_PR_CHBD001_DISPOSITIVO (visitante_id);

-- Cada vez que alguien completa el portal (una sesión de WiFi)
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_VISITA (
    id                  INTEGER NOT NULL,
    visitante_id        INTEGER NOT NULL,
    dispositivo_id      INTEGER,
    punto_acceso_id     INTEGER,
    ssid                TEXT,
    sitio               TEXT,
    ip                  TEXT,
    user_agent          TEXT,
    procedencia_tipo    TEXT    NOT NULL,          -- local · region · pais
    procedencia         TEXT    NOT NULL,          -- Huaral, Ica, Chile...
    minutos_otorgados   INTEGER NOT NULL,
    estado              TEXT    NOT NULL DEFAULT 'pendiente',
    error               TEXT,
    inicio_en           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expira_en           TEXT,
    CONSTRAINT PK_CHBD001_VISITA PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT FK_CHBD001_VISITA_VISITANTE FOREIGN KEY (visitante_id) REFERENCES TB_CH_PR_CHBD001_VISITANTE (id) ON DELETE CASCADE,
    CONSTRAINT FK_CHBD001_VISITA_DISPOSITIVO FOREIGN KEY (dispositivo_id) REFERENCES TB_CH_PR_CHBD001_DISPOSITIVO (id) ON DELETE SET NULL,
    CONSTRAINT FK_CHBD001_VISITA_PUNTO_ACCESO FOREIGN KEY (punto_acceso_id) REFERENCES TB_CH_PR_CHBD001_PUNTO_ACCESO (id) ON DELETE SET NULL,
    CONSTRAINT CK_CHBD001_VISITA_PROCEDENCIA_TIPO CHECK (procedencia_tipo IN ('local', 'region', 'pais')),
    CONSTRAINT CK_CHBD001_VISITA_ESTADO CHECK (estado IN ('pendiente', 'autorizado', 'error', 'demo'))
);
CREATE INDEX IF NOT EXISTS IX_CHBD001_VISITA_INICIO_EN ON TB_CH_PR_CHBD001_VISITA (inicio_en);
CREATE INDEX IF NOT EXISTS IX_CHBD001_VISITA_VISITANTE_ID ON TB_CH_PR_CHBD001_VISITA (visitante_id);
CREATE INDEX IF NOT EXISTS IX_CHBD001_VISITA_PUNTO_ACCESO_ID ON TB_CH_PR_CHBD001_VISITA (punto_acceso_id);
CREATE INDEX IF NOT EXISTS IX_CHBD001_VISITA_ESTADO ON TB_CH_PR_CHBD001_VISITA (estado);

-- Evidencia de autorizaciones (Ley N.° 29733): qué aceptó, cuándo, desde qué IP y qué versión
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_CONSENTIMIENTO (
    id                  INTEGER NOT NULL,
    visitante_id        INTEGER NOT NULL,
    visita_id           INTEGER,
    tipo                TEXT    NOT NULL,          -- terminos · promociones
    es_aceptado         INTEGER NOT NULL,
    version_terminos    TEXT    NOT NULL,
    ip                  TEXT,
    registrado_en       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT PK_CHBD001_CONSENTIMIENTO PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT FK_CHBD001_CONSENTIMIENTO_VISITANTE FOREIGN KEY (visitante_id) REFERENCES TB_CH_PR_CHBD001_VISITANTE (id) ON DELETE CASCADE,
    CONSTRAINT FK_CHBD001_CONSENTIMIENTO_VISITA FOREIGN KEY (visita_id) REFERENCES TB_CH_PR_CHBD001_VISITA (id) ON DELETE SET NULL,
    CONSTRAINT CK_CHBD001_CONSENTIMIENTO_TIPO CHECK (tipo IN ('terminos', 'promociones')),
    CONSTRAINT CK_CHBD001_CONSENTIMIENTO_ES_ACEPTADO CHECK (es_aceptado IN (0, 1))
);
CREATE INDEX IF NOT EXISTS IX_CHBD001_CONSENTIMIENTO_VISITANTE_ID ON TB_CH_PR_CHBD001_CONSENTIMIENTO (visitante_id);

-- =====================================================================
--  MÓDULO ADM · panel administrativo
-- =====================================================================

-- Colaborador con acceso al panel. Solo dos áreas:
--   soporte   = Soporte, Redes y Telecomunicaciones (acceso total)
--   comercial = Área Comercial (métricas, clientes y Excel)
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_USUARIO (
    id                  INTEGER NOT NULL,
    codigo              TEXT    NOT NULL COLLATE NOCASE,   -- código de colaborador (ej. CH0347)
    nombre              TEXT    NOT NULL,
    clave_hash          TEXT    NOT NULL,                  -- PBKDF2-SHA256
    rol                 TEXT    NOT NULL DEFAULT 'soporte',
    es_activo           INTEGER NOT NULL DEFAULT 1,
    debe_cambiar_clave  INTEGER NOT NULL DEFAULT 0,        -- 1 = tiene una clave temporal
    creado_en           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ultimo_acceso_en    TEXT,
    CONSTRAINT PK_CHBD001_USUARIO PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT UQ_CHBD001_USUARIO_CODIGO UNIQUE (codigo),
    CONSTRAINT CK_CHBD001_USUARIO_ROL CHECK (rol IN ('soporte', 'comercial')),
    CONSTRAINT CK_CHBD001_USUARIO_ES_ACTIVO CHECK (es_activo IN (0, 1)),
    CONSTRAINT CK_CHBD001_USUARIO_DEBE_CAMBIAR_CLAVE CHECK (debe_cambiar_clave IN (0, 1))
);

-- Sesión abierta en el panel (se guarda el SHA-256 del token, nunca el token)
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_SESION (
    token_hash  TEXT    NOT NULL,
    usuario_id  INTEGER NOT NULL,
    ip          TEXT,
    user_agent  TEXT,
    creado_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expira_en   TEXT    NOT NULL,
    CONSTRAINT PK_CHBD001_SESION PRIMARY KEY (token_hash),
    CONSTRAINT FK_CHBD001_SESION_USUARIO FOREIGN KEY (usuario_id) REFERENCES TB_CH_PR_CHBD001_USUARIO (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS IX_CHBD001_SESION_EXPIRA_EN ON TB_CH_PR_CHBD001_SESION (expira_en);

-- Registro de auditoría: ingresos, cambios de cuentas y antenas, exportaciones
CREATE TABLE IF NOT EXISTS TB_CH_PR_CHBD001_AUDITORIA (
    id              INTEGER NOT NULL,
    registrado_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    usuario_id      INTEGER,
    codigo_usuario  TEXT,                          -- se conserva aunque la cuenta se borre
    accion          TEXT    NOT NULL,              -- login_ok, login_fallido, usuario_creado, exportacion...
    detalle         TEXT,
    ip              TEXT,
    CONSTRAINT PK_CHBD001_AUDITORIA PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT FK_CHBD001_AUDITORIA_USUARIO FOREIGN KEY (usuario_id) REFERENCES TB_CH_PR_CHBD001_USUARIO (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS IX_CHBD001_AUDITORIA_REGISTRADO_EN ON TB_CH_PR_CHBD001_AUDITORIA (registrado_en);

-- =====================================================================
--  VISTAS
-- =====================================================================

-- Una fila por visita con todos sus datos: reportes y exportación a Excel
DROP VIEW IF EXISTS VW_CH_PR_CHBD001_REGISTRO_VISITA;
CREATE VIEW VW_CH_PR_CHBD001_REGISTRO_VISITA AS
SELECT
    v.id                     AS visita_id,
    v.inicio_en,
    p.id                     AS visitante_id,
    p.nombre,
    p.apellido,
    p.tipo_documento,
    p.numero_documento,
    p.correo,
    p.celular,
    v.procedencia_tipo,
    v.procedencia,
    p.acepta_promociones,
    p.total_visitas,
    d.mac                    AS mac_dispositivo,
    pa.mac                   AS mac_punto_acceso,
    COALESCE(pa.nombre, '')  AS nombre_punto_acceso,
    v.ssid,
    v.sitio,
    v.ip,
    v.minutos_otorgados,
    v.estado,
    v.expira_en
FROM TB_CH_PR_CHBD001_VISITA v
JOIN TB_CH_PR_CHBD001_VISITANTE p          ON p.id  = v.visitante_id
LEFT JOIN TB_CH_PR_CHBD001_DISPOSITIVO d   ON d.id  = v.dispositivo_id
LEFT JOIN TB_CH_PR_CHBD001_PUNTO_ACCESO pa ON pa.id = v.punto_acceso_id;
