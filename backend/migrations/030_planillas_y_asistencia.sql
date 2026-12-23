-- Planillas de rendición firmadas (BTU) y respuestas a las invitaciones. Correr después de la 029.
USE emaus_relevamiento;

ALTER TABLE seg_agenda ADD COLUMN IF NOT EXISTS secuencia_horario INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS seg_asistencia (
  id INTEGER AUTO_INCREMENT PRIMARY KEY,
  agenda_id INTEGER NOT NULL,
  mail VARCHAR(200) NOT NULL,
  respuesta VARCHAR(8) NOT NULL,
  respondido_en VARCHAR(16) NOT NULL,
  UNIQUE KEY uq_seg_asistencia (agenda_id, mail)
);

CREATE TABLE IF NOT EXISTS seg_correo_estado (
  id INTEGER PRIMARY KEY,
  validez VARCHAR(20) NULL,
  ultimo_uid INTEGER NOT NULL DEFAULT 0,
  revisado_en DATETIME NULL
);

CREATE TABLE IF NOT EXISTS btu_rendicion_archivo (
  id INTEGER AUTO_INCREMENT PRIMARY KEY,
  emaus_id INTEGER NOT NULL,
  anio INTEGER NOT NULL,
  mes INTEGER NOT NULL,
  nombre VARCHAR(255) NOT NULL,
  clave VARCHAR(300) NOT NULL,
  tipo VARCHAR(100) NOT NULL,
  tamano INTEGER NOT NULL,
  subido BOOLEAN NOT NULL DEFAULT 0,
  creado_por INTEGER NOT NULL,
  creado_en DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_planilla_emaus (emaus_id, anio)
);
