-- 2026-12-31: Cobro al cliente en garantías cuando el daño es en parte suyo.
-- Es aparte de la diferencia que se cobra al cambiar el equipo por otro.

ALTER TABLE warranty_claims
    ADD COLUMN IF NOT EXISTS charge_amount NUMERIC(12,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS charge_reason VARCHAR(300),
    ADD COLUMN IF NOT EXISTS charge_payment_method VARCHAR(20),
    ADD COLUMN IF NOT EXISTS charge_payment_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS charged_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS charged_by BIGINT REFERENCES users(id) ON DELETE RESTRICT;

ALTER TABLE warranty_claims DROP CONSTRAINT IF EXISTS warranty_claims_charge_chk;
ALTER TABLE warranty_claims ADD CONSTRAINT warranty_claims_charge_chk CHECK (
    charge_amount = 0
    OR (charge_amount > 0 AND charge_reason IS NOT NULL
        AND charge_payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto'))
);
