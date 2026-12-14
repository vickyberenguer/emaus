-- Módulo BTU (gestión de Becas Terciario Universitarias).
-- Reemplaza las planillas "0 - <EMAÚS> BTU ..." de Drive y la planilla
-- CONTROL INFO BTU. Convive con btu_becario / btu_becario_mes (migración 020),
-- que siguen alimentando el Tablero hasta que se migre a estas tablas.

-- Rol nuevo "btu": acceso solo al módulo BTU (administrativo).
ALTER TABLE usuarios
    MODIFY COLUMN rol ENUM('atl','responsable','admin','tablero','btu') NOT NULL;

-- La persona becada (se carga una sola vez y se reutiliza entre años).
CREATE TABLE IF NOT EXISTS btu_persona (
    id                BIGINT AUTO_INCREMENT PRIMARY KEY,
    dni               VARCHAR(20)  NULL,
    apellido_nombres  VARCHAR(200) NOT NULL,
    sexo              VARCHAR(1)   NULL COMMENT 'F | M',
    fecha_nacimiento  DATE NULL,
    creado_en         DATETIME DEFAULT CURRENT_TIMESTAMP,
    actualizado_en    DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_btu_persona_dni (dni)
);

-- La beca de una persona en un Emaús y un año (equivale a la fila de la hoja anual).
CREATE TABLE IF NOT EXISTS btu_beca (
    id                       BIGINT AUTO_INCREMENT PRIMARY KEY,
    persona_id               BIGINT NOT NULL,
    emaus_id                 INT NOT NULL,
    anio                     SMALLINT NOT NULL,
    nro                      SMALLINT NULL,
    institucion              VARCHAR(250) NULL,
    nivel                    VARCHAR(20)  NULL COMMENT 'Terciario | Universitario',
    ambito                   VARCHAR(20)  NULL COMMENT 'Publico | Privado',
    carrera                  VARCHAR(250) NULL,
    rama                     VARCHAR(50)  NULL,
    duracion_carrera         SMALLINT NULL,
    anio_inicio_carrera      SMALLINT NULL,
    anio_inicio_beca         SMALLINT NULL,
    anio_cursada             SMALLINT NULL,
    percibe_progresar        BOOLEAN NULL,
    espacio_educativo        VARCHAR(200) NULL,
    componente_plan          VARCHAR(100) NULL,
    mes_inicio               TINYINT NOT NULL DEFAULT 2 COMMENT '2=febrero .. 12=diciembre',
    mes_fin                  TINYINT NULL COMMENT 'último mes cobrado si se dio de baja',
    estado                   VARCHAR(20) NOT NULL DEFAULT 'activa' COMMENT 'activa | baja | egresada',
    motivo_baja              VARCHAR(200) NULL,
    continua_anio_siguiente  BOOLEAN NULL,
    observaciones            TEXT NULL,
    certificado_url          VARCHAR(500) NULL COMMENT 'link (o nombre de archivo) en Drive',
    certificado_estado       VARCHAR(20) NOT NULL DEFAULT 'pendiente' COMMENT 'pendiente | presentado | aprobado | rechazado',
    revisar                  BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'datos a revisar (ej. tras el cierre de año)',
    reemplaza_a_beca_id      BIGINT NULL,
    origen                   VARCHAR(20) NOT NULL DEFAULT 'plataforma' COMMENT 'plataforma | planilla',
    creado_en                DATETIME DEFAULT CURRENT_TIMESTAMP,
    actualizado_en           DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (persona_id) REFERENCES btu_persona(id),
    FOREIGN KEY (emaus_id) REFERENCES emaus(id),
    UNIQUE KEY uq_btu_beca_persona_anio (persona_id, anio),
    KEY ix_btu_beca_emaus_anio (emaus_id, anio)
);

-- Pago de un mes según la rendición de la diócesis (planilla con firmas).
CREATE TABLE IF NOT EXISTS btu_pago (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    beca_id         BIGINT NOT NULL,
    mes             TINYINT NOT NULL,
    pagado          BOOLEAN NOT NULL DEFAULT TRUE,
    monto           DECIMAL(12,2) NULL,
    observacion     VARCHAR(250) NULL,
    usuario_id      INT NULL,
    registrado_en   DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (beca_id) REFERENCES btu_beca(id) ON DELETE CASCADE,
    UNIQUE KEY uq_btu_pago_beca_mes (beca_id, mes)
);

-- Cupo y monto mensual por Emaús y año (antes "CANT. BTU" de CONTROL INFO BTU).
CREATE TABLE IF NOT EXISTS btu_cupo (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    emaus_id       INT NOT NULL,
    anio           SMALLINT NOT NULL,
    cupo           SMALLINT NOT NULL DEFAULT 0,
    monto_mensual  DECIMAL(12,2) NULL,
    observaciones  TEXT NULL,
    FOREIGN KEY (emaus_id) REFERENCES emaus(id),
    UNIQUE KEY uq_btu_cupo_emaus_anio (emaus_id, anio)
);

-- Registro de cambios (quién hizo qué y cuándo).
CREATE TABLE IF NOT EXISTS btu_historial (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    beca_id     BIGINT NULL,
    persona_id  BIGINT NULL,
    usuario_id  INT NULL,
    accion      VARCHAR(40) NOT NULL,
    detalle     TEXT NULL,
    fecha       DATETIME DEFAULT CURRENT_TIMESTAMP,
    KEY ix_btu_historial_beca (beca_id),
    KEY ix_btu_historial_persona (persona_id)
);
