-- Un admin puede hacer seguimiento de un proyecto, además de su referente.
USE emaus_relevamiento;

ALTER TABLE seg_proyecto ADD COLUMN IF NOT EXISTS admin_id INT NULL;
