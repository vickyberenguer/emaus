-- Teléfono de cada usuario (para el botón "Avisar por WhatsApp").
-- Correr ANTES de subir el backend nuevo: sin la columna, el ingreso falla.
ALTER TABLE usuarios ADD COLUMN telefono VARCHAR(30) NULL AFTER email;
