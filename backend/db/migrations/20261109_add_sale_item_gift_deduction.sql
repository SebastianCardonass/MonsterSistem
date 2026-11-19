-- ---------------------------------------------------------------------------
-- Deducción interna por obsequio absorbida por equipos en una venta
-- ---------------------------------------------------------------------------
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS gift_deduction NUMERIC(12,2) NOT NULL DEFAULT 0;

ALTER TABLE sale_items DROP CONSTRAINT IF EXISTS sale_items_gift_deduction_chk;
ALTER TABLE sale_items
    ADD CONSTRAINT sale_items_gift_deduction_chk CHECK (gift_deduction >= 0);
