-- Hash del contenido (solo datos) de cada hoja de la planilla de un Emaús, por
-- año/semestre. El scraper lo compara en cada sync: si cambia algún dato de una
-- hoja de un Emaús ya aprobado, la aprobación vuelve a 'pendiente' para revisar
-- errores/advertencias. No depende de la fecha de modificación de Drive.
CREATE TABLE IF NOT EXISTS control_hoja_hash (
  emaus_id       INT          NOT NULL,
  anio           SMALLINT     NOT NULL,
  semestre       VARCHAR(1)   NOT NULL,
  hoja_nombre    VARCHAR(200) NOT NULL,
  contenido_hash CHAR(40)     NOT NULL,
  actualizado_en DATETIME     NOT NULL,
  PRIMARY KEY (emaus_id, anio, semestre, hoja_nombre)
);
