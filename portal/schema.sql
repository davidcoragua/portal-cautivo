-- =====================================================================
--  Base de datos · Portal Cautivo WiFi · El Castillo de Chancay
--  Motor: SQLite 3 (incluido en Python). Se crea sola al iniciar el servidor.
--
--  Nomenclatura (ver docs/base-de-datos.md):
--    · Prefijo por módulo:  wifi_ = portal de visitantes · adm_ = panel administrativo · vw_ = vistas
--    · Tablas en singular, snake_case, sin tildes.
--    · Clave primaria: id · Clave foránea: <entidad>_id
--    · Fechas y horas en UTC (ISO-8601) con sufijo _en
--    · Booleanos (0/1) con prefijo es_ / acepta_ / debe_
--    · Restricciones con nombre: pk_ fk_ uq_ ck_ · Índices: ix_<tabla>_<columna>
-- =====================================================================

PRAGMA foreign_keys = ON;

-- =====================================================================
--  MÓDULO WIFI · datos de los visitantes
-- =====================================================================

-- Persona registrada en el portal (una por documento de identidad)
CREATE TABLE IF NOT EXISTS wifi_visitante (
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
    CONSTRAINT pk_wifi_visitante PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT uq_wifi_visitante_documento UNIQUE (tipo_documento, numero_documento),
    CONSTRAINT ck_wifi_visitante_tipo_documento CHECK (tipo_documento IN ('DNI', 'CE', 'PAS')),
    CONSTRAINT ck_wifi_visitante_acepta_promociones CHECK (acepta_promociones IN (0, 1))
);
CREATE INDEX IF NOT EXISTS ix_wifi_visitante_correo ON wifi_visitante (correo);
CREATE INDEX IF NOT EXISTS ix_wifi_visitante_creado_en ON wifi_visitante (creado_en);

-- Antena (punto de acceso UniFi). Se registra sola; el nombre y la zona se ponen desde el panel.
CREATE TABLE IF NOT EXISTS wifi_punto_acceso (
    id          INTEGER NOT NULL,
    mac         TEXT    NOT NULL,                  -- aa:bb:cc:dd:ee:ff
    nombre      TEXT,                              -- Explanada, Piscina Norte, Hotel Camelot...
    zona        TEXT,
    sitio       TEXT    NOT NULL DEFAULT 'default',
    creado_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT pk_wifi_punto_acceso PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT uq_wifi_punto_acceso_mac UNIQUE (mac)
);

-- Celular o laptop del visitante, identificado por su MAC
CREATE TABLE IF NOT EXISTS wifi_dispositivo (
    id                   INTEGER NOT NULL,
    mac                  TEXT    NOT NULL,
    visitante_id         INTEGER,
    primera_conexion_en  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ultima_conexion_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT pk_wifi_dispositivo PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT uq_wifi_dispositivo_mac UNIQUE (mac),
    CONSTRAINT fk_wifi_dispositivo_visitante FOREIGN KEY (visitante_id) REFERENCES wifi_visitante (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_wifi_dispositivo_visitante_id ON wifi_dispositivo (visitante_id);

-- Cada vez que alguien completa el portal (una sesión de WiFi)
CREATE TABLE IF NOT EXISTS wifi_visita (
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
    CONSTRAINT pk_wifi_visita PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT fk_wifi_visita_visitante FOREIGN KEY (visitante_id) REFERENCES wifi_visitante (id) ON DELETE CASCADE,
    CONSTRAINT fk_wifi_visita_dispositivo FOREIGN KEY (dispositivo_id) REFERENCES wifi_dispositivo (id) ON DELETE SET NULL,
    CONSTRAINT fk_wifi_visita_punto_acceso FOREIGN KEY (punto_acceso_id) REFERENCES wifi_punto_acceso (id) ON DELETE SET NULL,
    CONSTRAINT ck_wifi_visita_procedencia_tipo CHECK (procedencia_tipo IN ('local', 'region', 'pais')),
    CONSTRAINT ck_wifi_visita_estado CHECK (estado IN ('pendiente', 'autorizado', 'error', 'demo'))
);
CREATE INDEX IF NOT EXISTS ix_wifi_visita_inicio_en ON wifi_visita (inicio_en);
CREATE INDEX IF NOT EXISTS ix_wifi_visita_visitante_id ON wifi_visita (visitante_id);
CREATE INDEX IF NOT EXISTS ix_wifi_visita_punto_acceso_id ON wifi_visita (punto_acceso_id);
CREATE INDEX IF NOT EXISTS ix_wifi_visita_estado ON wifi_visita (estado);

-- Evidencia de autorizaciones (Ley N.° 29733): qué aceptó, cuándo, desde qué IP y qué versión
CREATE TABLE IF NOT EXISTS wifi_consentimiento (
    id                  INTEGER NOT NULL,
    visitante_id        INTEGER NOT NULL,
    visita_id           INTEGER,
    tipo                TEXT    NOT NULL,          -- terminos · promociones
    es_aceptado         INTEGER NOT NULL,
    version_terminos    TEXT    NOT NULL,
    ip                  TEXT,
    registrado_en       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT pk_wifi_consentimiento PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT fk_wifi_consentimiento_visitante FOREIGN KEY (visitante_id) REFERENCES wifi_visitante (id) ON DELETE CASCADE,
    CONSTRAINT fk_wifi_consentimiento_visita FOREIGN KEY (visita_id) REFERENCES wifi_visita (id) ON DELETE SET NULL,
    CONSTRAINT ck_wifi_consentimiento_tipo CHECK (tipo IN ('terminos', 'promociones')),
    CONSTRAINT ck_wifi_consentimiento_es_aceptado CHECK (es_aceptado IN (0, 1))
);
CREATE INDEX IF NOT EXISTS ix_wifi_consentimiento_visitante_id ON wifi_consentimiento (visitante_id);

-- =====================================================================
--  MÓDULO ADM · panel administrativo
-- =====================================================================

-- Colaborador con acceso al panel. Solo dos áreas:
--   soporte   = Soporte, Redes y Telecomunicaciones (acceso total)
--   comercial = Área Comercial (métricas, clientes y Excel)
CREATE TABLE IF NOT EXISTS adm_usuario (
    id                  INTEGER NOT NULL,
    codigo              TEXT    NOT NULL COLLATE NOCASE,   -- código de colaborador (ej. CH0347)
    nombre              TEXT    NOT NULL,
    clave_hash          TEXT    NOT NULL,                  -- PBKDF2-SHA256
    rol                 TEXT    NOT NULL DEFAULT 'soporte',
    es_activo           INTEGER NOT NULL DEFAULT 1,
    debe_cambiar_clave  INTEGER NOT NULL DEFAULT 0,        -- 1 = tiene una clave temporal
    creado_en           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    ultimo_acceso_en    TEXT,
    CONSTRAINT pk_adm_usuario PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT uq_adm_usuario_codigo UNIQUE (codigo),
    CONSTRAINT ck_adm_usuario_rol CHECK (rol IN ('soporte', 'comercial')),
    CONSTRAINT ck_adm_usuario_es_activo CHECK (es_activo IN (0, 1)),
    CONSTRAINT ck_adm_usuario_debe_cambiar_clave CHECK (debe_cambiar_clave IN (0, 1))
);

-- Sesión abierta en el panel (se guarda el SHA-256 del token, nunca el token)
CREATE TABLE IF NOT EXISTS adm_sesion (
    token_hash  TEXT    NOT NULL,
    usuario_id  INTEGER NOT NULL,
    ip          TEXT,
    user_agent  TEXT,
    creado_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expira_en   TEXT    NOT NULL,
    CONSTRAINT pk_adm_sesion PRIMARY KEY (token_hash),
    CONSTRAINT fk_adm_sesion_usuario FOREIGN KEY (usuario_id) REFERENCES adm_usuario (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_adm_sesion_expira_en ON adm_sesion (expira_en);

-- Registro de auditoría: ingresos, cambios de cuentas y antenas, exportaciones
CREATE TABLE IF NOT EXISTS adm_auditoria (
    id              INTEGER NOT NULL,
    registrado_en   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    usuario_id      INTEGER,
    codigo_usuario  TEXT,                          -- se conserva aunque la cuenta se borre
    accion          TEXT    NOT NULL,              -- login_ok, login_fallido, usuario_creado, exportacion...
    detalle         TEXT,
    ip              TEXT,
    CONSTRAINT pk_adm_auditoria PRIMARY KEY (id AUTOINCREMENT),
    CONSTRAINT fk_adm_auditoria_usuario FOREIGN KEY (usuario_id) REFERENCES adm_usuario (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_adm_auditoria_registrado_en ON adm_auditoria (registrado_en);

-- =====================================================================
--  VISTAS
-- =====================================================================

-- Una fila por visita con todos sus datos: reportes y exportación a Excel
DROP VIEW IF EXISTS vw_registro_visita;
CREATE VIEW vw_registro_visita AS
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
FROM wifi_visita v
JOIN wifi_visitante p          ON p.id  = v.visitante_id
LEFT JOIN wifi_dispositivo d   ON d.id  = v.dispositivo_id
LEFT JOIN wifi_punto_acceso pa ON pa.id = v.punto_acceso_id;
