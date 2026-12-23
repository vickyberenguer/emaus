-- Avisos a los ATL desde Seguimiento. Correr después de la 030.
USE emaus_relevamiento;

ALTER TABLE seg_destino ADD COLUMN IF NOT EXISTS solo_atl BOOLEAN NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS seg_copia (
  id INTEGER AUTO_INCREMENT PRIMARY KEY,
  mensaje_id INTEGER NOT NULL,
  usuario_id INTEGER NOT NULL,
  emaus_id INTEGER NOT NULL,
  INDEX idx_seg_copia_mensaje (mensaje_id)
);

CREATE TABLE IF NOT EXISTS seg_mail (
  usuario_id INTEGER PRIMARY KEY,
  mail VARCHAR(200) NOT NULL
);
