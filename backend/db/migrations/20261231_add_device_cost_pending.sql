-- 2026-12-31: Equipos ingresados sin saber todavía el costo de compra.
-- El costo queda en 0 y el equipo aparece en Inventario > Costos pendientes.

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS cost_pending BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS devices_cost_pending_idx ON devices (store_id)
    WHERE cost_pending AND deleted_at IS NULL;
