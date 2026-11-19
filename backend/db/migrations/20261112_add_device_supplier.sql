-- 2026-11-12: Agregar proveedor opcional a dispositivos
-- Permite asociar un proveedor al ingresar un equipo (especialmente con deuda pendiente)
-- para filtrar equipos pendientes de definir por proveedor.

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS supplier_id BIGINT REFERENCES people(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS supplier_name VARCHAR(150);

CREATE INDEX IF NOT EXISTS devices_supplier_id_idx ON devices (supplier_id) WHERE deleted_at IS NULL;
