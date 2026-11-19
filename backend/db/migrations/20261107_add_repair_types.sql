-- Migración 20261107_add_repair_types.sql
-- Tipos de reparación solicitados para Mantenimiento / Taller.
-- Idempotente: no duplica registros si ya existen con el mismo nombre.

INSERT INTO repair_types (name, default_hours, description)
SELECT 'Cambio de batería', 4, 'Reemplazo de batería original o compatible'
WHERE NOT EXISTS (
    SELECT 1 FROM repair_types WHERE lower(name) = lower('Cambio de batería') AND deleted_at IS NULL
);

INSERT INTO repair_types (name, default_hours, description)
SELECT 'Cambio de pantalla', 6, 'Reemplazo de módulo de pantalla'
WHERE NOT EXISTS (
    SELECT 1 FROM repair_types WHERE lower(name) = lower('Cambio de pantalla') AND deleted_at IS NULL
);

INSERT INTO repair_types (name, default_hours, description)
SELECT 'Cambio de coca trasera', 6, 'Reemplazo de coca o tapa trasera'
WHERE NOT EXISTS (
    SELECT 1 FROM repair_types WHERE lower(name) = lower('Cambio de coca trasera') AND deleted_at IS NULL
);

INSERT INTO repair_types (name, default_hours, description)
SELECT 'Cambio de flex', 6, 'Reemplazo del flex de carga, pantalla o botones'
WHERE NOT EXISTS (
    SELECT 1 FROM repair_types WHERE lower(name) = lower('Cambio de flex') AND deleted_at IS NULL
);
