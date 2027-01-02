-- 2026-12-31: Escoger de dónde se descuenta el costo de un mantenimiento.
-- cost_source NULL = órdenes anteriores a este cambio, conservan su cálculo.
-- devices.repair_cost es la parte de purchase_price que ya se descontó por
-- mantenimiento, para no restarla dos veces del plante.

ALTER TABLE maintenance_orders
    ADD COLUMN IF NOT EXISTS cost_source VARCHAR(10),
    ADD COLUMN IF NOT EXISTS cost_movement_id BIGINT REFERENCES cash_movements(id) ON DELETE RESTRICT;

ALTER TABLE maintenance_orders DROP CONSTRAINT IF EXISTS maintenance_cost_source_chk;
ALTER TABLE maintenance_orders ADD CONSTRAINT maintenance_cost_source_chk
    CHECK (cost_source IS NULL OR cost_source IN ('plante', 'caja'));

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS repair_cost NUMERIC(12,2) NOT NULL DEFAULT 0;
