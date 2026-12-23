-- Módulo Seguimiento. Solo crea tablas nuevas: no toca las existentes.
-- Correr antes de subir el backend nuevo.
USE emaus_relevamiento;

CREATE TABLE IF NOT EXISTS seg_accion (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    texto VARCHAR(200) NOT NULL, 
    meses VARCHAR(40) NOT NULL, 
    desde_anio SMALLINT NOT NULL, 
    desde_mes SMALLINT NOT NULL, 
    activa TINYINT(1) NOT NULL, 
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS seg_accion_estado (
    accion_id INTEGER NOT NULL, 
    emaus_id INTEGER NOT NULL, 
    anio SMALLINT NOT NULL, 
    mes SMALLINT NOT NULL, 
    estado VARCHAR(10) NOT NULL, 
    usuario_id INTEGER NOT NULL, 
    PRIMARY KEY (accion_id, emaus_id, anio, mes)
);

CREATE TABLE IF NOT EXISTS seg_actividad (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    emaus_id INTEGER, 
    tipo VARCHAR(30) NOT NULL, 
    fecha DATE NOT NULL, 
    con_quien VARCHAR(300), 
    temas TEXT NOT NULL, 
    creado_por INTEGER NOT NULL, 
    creado_en DATETIME DEFAULT now(), 
    PRIMARY KEY (id),
    KEY ix_seg_actividad_emaus_id (emaus_id)
);

CREATE TABLE IF NOT EXISTS seg_contacto (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    emaus_id INTEGER NOT NULL, 
    nombre VARCHAR(200) NOT NULL, 
    rol VARCHAR(60) NOT NULL, 
    telefono VARCHAR(30), 
    mail VARCHAR(200), 
    activo TINYINT(1) NOT NULL, 
    PRIMARY KEY (id),
    KEY ix_seg_contacto_emaus_id (emaus_id)
);

CREATE TABLE IF NOT EXISTS seg_destino (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    mensaje_id INTEGER NOT NULL, 
    emaus_id INTEGER, 
    usuario_id INTEGER, 
    asignado VARCHAR(200), 
    cumplido TINYINT(1) NOT NULL, 
    cumplido_por INTEGER, 
    cumplido_en DATETIME, 
    PRIMARY KEY (id),
    KEY ix_seg_destino_emaus_id (emaus_id),
    KEY ix_seg_destino_mensaje_id (mensaje_id),
    KEY ix_seg_destino_usuario_id (usuario_id)
);

CREATE TABLE IF NOT EXISTS seg_mensaje (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    tipo VARCHAR(10) NOT NULL, 
    titulo VARCHAR(200) NOT NULL, 
    detalle TEXT, 
    tema VARCHAR(40), 
    vence DATE, 
    urgente TINYINT(1) NOT NULL, 
    solo_nacional TINYINT(1) NOT NULL, 
    para VARCHAR(12) NOT NULL, 
    creado_por INTEGER NOT NULL, 
    creado_en DATETIME DEFAULT now(), 
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS seg_meta (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    emaus_id INTEGER NOT NULL, 
    anio SMALLINT NOT NULL, 
    semestre VARCHAR(1) NOT NULL, 
    texto TEXT NOT NULL, 
    cumplida BOOL, 
    creado_por INTEGER NOT NULL, 
    PRIMARY KEY (id),
    KEY ix_seg_meta_emaus_id (emaus_id)
);

CREATE TABLE IF NOT EXISTS seg_respuesta (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    mensaje_id INTEGER NOT NULL, 
    usuario_id INTEGER NOT NULL, 
    texto TEXT NOT NULL, 
    creado_en DATETIME DEFAULT now(), 
    PRIMARY KEY (id),
    KEY ix_seg_respuesta_mensaje_id (mensaje_id)
);

CREATE TABLE IF NOT EXISTS seg_visto (
    mensaje_id INTEGER NOT NULL, 
    usuario_id INTEGER NOT NULL, 
    PRIMARY KEY (mensaje_id, usuario_id)
);
