-- 2026-12-31: Quién responde por el daño en una garantía. Si responde el local,
-- el costo del arreglo sale del plante o de la caja del día (local_cost_source).
-- responsible NULL = por definir en la revisión.

ALTER TABLE warranty_claims
    ADD COLUMN IF NOT EXISTS responsible VARCHAR(12),
    ADD COLUMN IF NOT EXISTS local_cost NUMERIC(12,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS local_cost_source VARCHAR(10),
    ADD COLUMN IF NOT EXISTS local_cost_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS local_cost_by BIGINT REFERENCES users(id) ON DELETE RESTRICT;

ALTER TABLE warranty_claims DROP CONSTRAINT IF EXISTS warranty_claims_responsible_chk;
ALTER TABLE warranty_claims ADD CONSTRAINT warranty_claims_responsible_chk
    CHECK (responsible IS NULL OR responsible IN ('local', 'cliente', 'compartido'));

ALTER TABLE warranty_claims DROP CONSTRAINT IF EXISTS warranty_claims_local_cost_chk;
ALTER TABLE warranty_claims ADD CONSTRAINT warranty_claims_local_cost_chk CHECK (
    local_cost = 0
    OR (local_cost > 0 AND local_cost_at IS NOT NULL
        AND local_cost_source IS NOT NULL AND local_cost_source IN ('plante', 'caja'))
);

UPDATE warranty_claims SET responsible = 'cliente'
WHERE responsible IS NULL AND charge_amount > 0;
