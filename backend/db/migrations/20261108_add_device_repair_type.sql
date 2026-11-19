-- Migración 20261108_add_device_repair_type.sql
-- Agrega repair_type_id a devices para asociar el tipo de reparación pendiente al ingresar un equipo.

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS repair_type_id BIGINT REFERENCES repair_types(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS devices_repair_type_idx
    ON devices (repair_type_id)
    WHERE repair_type_id IS NOT NULL;
