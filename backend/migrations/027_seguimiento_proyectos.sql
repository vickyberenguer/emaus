-- Seguimiento, segunda entrega: proyectos, mapa, historial, adjuntos y avisos.
-- Correr después de la 026 y antes de subir el backend nuevo. No toca las tablas anteriores a Seguimiento.
USE emaus_relevamiento;

CREATE TABLE IF NOT EXISTS seg_ee_ubicacion (
	ee_id INTEGER NOT NULL, 
	lat FLOAT(53), 
	lng FLOAT(53), 
	fuente VARCHAR(12) NOT NULL, 
	link VARCHAR(500), 
	actualizado_por INTEGER, 
	actualizado_en DATETIME DEFAULT now(), 
	PRIMARY KEY (ee_id)
);

CREATE TABLE IF NOT EXISTS seg_asignacion (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	emaus_id INTEGER NOT NULL, 
	usuario_id INTEGER NOT NULL, 
	desde DATE, 
	hasta DATE, 
	cambiado_por INTEGER, 
	PRIMARY KEY (id), 
	KEY ix_seg_asignacion_emaus_id (emaus_id)
);

CREATE TABLE IF NOT EXISTS seg_priorizacion (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	nombre VARCHAR(80) NOT NULL, 
	activa BOOL NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS seg_proyecto (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	diocesis_id INTEGER NOT NULL, 
	nombre VARCHAR(200) NOT NULL, 
	referente_id INTEGER, 
	priorizaciones VARCHAR(100), 
	responsable_local VARCHAR(200), 
	inicio DATE, 
	fin DATE, 
	estado VARCHAR(12) NOT NULL, 
	presupuesto VARCHAR(100), 
	participantes INTEGER, 
	descripcion TEXT, 
	activo BOOL NOT NULL, 
	PRIMARY KEY (id), 
	KEY ix_seg_proyecto_diocesis_id (diocesis_id)
);

CREATE TABLE IF NOT EXISTS seg_hito (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	proyecto_id INTEGER NOT NULL, 
	tipo VARCHAR(10) NOT NULL, 
	texto VARCHAR(200) NOT NULL, 
	fecha DATE, 
	hecho BOOL NOT NULL, 
	PRIMARY KEY (id), 
	KEY ix_seg_hito_proyecto_id (proyecto_id)
);

CREATE TABLE IF NOT EXISTS seg_adjunto (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	actividad_id INTEGER, 
	proyecto_id INTEGER, 
	nombre VARCHAR(200) NOT NULL, 
	clave VARCHAR(300) NOT NULL, 
	tipo VARCHAR(100) NOT NULL, 
	tamano INTEGER NOT NULL, 
	subido BOOL NOT NULL, 
	creado_por INTEGER NOT NULL, 
	creado_en DATETIME DEFAULT now(), 
	PRIMARY KEY (id), 
	KEY ix_seg_adjunto_actividad_id (actividad_id), 
	KEY ix_seg_adjunto_proyecto_id (proyecto_id)
);

CREATE TABLE IF NOT EXISTS seg_push (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	usuario_id INTEGER NOT NULL, 
	endpoint VARCHAR(700) NOT NULL, 
	p256dh VARCHAR(100) NOT NULL, 
	auth VARCHAR(50) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (endpoint), 
	KEY ix_seg_push_usuario_id (usuario_id)
);

ALTER TABLE seg_actividad ADD COLUMN IF NOT EXISTS proyecto_id INT NULL;
ALTER TABLE seg_contacto ADD COLUMN IF NOT EXISTS proyecto_id INT NULL;
ALTER TABLE seg_meta ADD COLUMN IF NOT EXISTS proyecto_id INT NULL;
ALTER TABLE seg_destino ADD COLUMN IF NOT EXISTS proyecto_id INT NULL;
ALTER TABLE seg_contacto MODIFY COLUMN emaus_id INT NULL;
ALTER TABLE seg_meta MODIFY COLUMN emaus_id INT NULL;

INSERT INTO seg_priorizacion (nombre, activa)
SELECT n, 1 FROM (SELECT 'Primera Infancia' AS n UNION SELECT 'Alfabetización' UNION SELECT 'Proyecto de vida') t
WHERE NOT EXISTS (SELECT 1 FROM seg_priorizacion);
