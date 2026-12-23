-- Agenda (reuniones y visitas), articulaciones con establecimientos y talleres cargados en la plataforma.
USE emaus_relevamiento;

CREATE TABLE IF NOT EXISTS seg_agenda (
  id INTEGER AUTO_INCREMENT PRIMARY KEY,
  tipo VARCHAR(30) NOT NULL,
  titulo VARCHAR(200) NOT NULL,
  fecha DATE NOT NULL,
  hora VARCHAR(5) NULL,
  duracion_min INTEGER NULL,
  lugar VARCHAR(300) NULL,
  detalle TEXT NULL,
  emaus_id INTEGER NULL,
  proyecto_id INTEGER NULL,
  participantes VARCHAR(500) NULL,
  invitados VARCHAR(1000) NULL,
  invitados_avisados VARCHAR(2000) NULL,
  estado VARCHAR(12) NOT NULL DEFAULT 'programada',
  secuencia INTEGER NOT NULL DEFAULT 0,
  actividad_id INTEGER NULL,
  creado_por INTEGER NOT NULL,
  creado_en DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_seg_agenda_fecha (fecha)
);

CREATE TABLE IF NOT EXISTS seg_articulacion (
  id INTEGER AUTO_INCREMENT PRIMARY KEY,
  emaus_id INTEGER NOT NULL,
  establecimiento_id INTEGER NULL,
  nombre VARCHAR(500) NOT NULL,
  localidad VARCHAR(200) NULL,
  activa BOOLEAN NOT NULL DEFAULT 1,
  acciones VARCHAR(100) NULL,
  detalle TEXT NULL,
  desde DATE NULL,
  hasta DATE NULL,
  actualizado_por INTEGER NOT NULL,
  UNIQUE KEY uq_seg_articulacion (emaus_id, establecimiento_id)
);

CREATE TABLE IF NOT EXISTS seg_taller (
  id INTEGER AUTO_INCREMENT PRIMARY KEY,
  emaus_id INTEGER NOT NULL,
  fecha DATE NOT NULL,
  eje VARCHAR(100) NOT NULL,
  tematica VARCHAR(300) NOT NULL,
  participantes INTEGER NULL,
  espacio VARCHAR(300) NULL,
  capacitadores VARCHAR(500) NULL,
  notas TEXT NULL,
  creado_por INTEGER NOT NULL,
  creado_en DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_seg_taller_emaus (emaus_id)
);
