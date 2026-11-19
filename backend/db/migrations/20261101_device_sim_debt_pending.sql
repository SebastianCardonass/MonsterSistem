-- 2026-11-01: Tipo de SIM (fisica/digital) y marca de deuda pendiente en devices.
-- sim_type se llena solo para teléfonos (category_kind = 'phone'); debt_pending
-- indica que el equipo entró sin deuda definida y debe resolverse en el módulo
-- Deudas (define purchase_price y crea la Debt, y limpia la marca).

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS sim_type VARCHAR(10),
    ADD COLUMN IF NOT EXISTS debt_pending BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE devices
    DROP CONSTRAINT IF EXISTS devices_sim_type_chk;

ALTER TABLE devices
    ADD CONSTRAINT devices_sim_type_chk
    CHECK (sim_type IS NULL OR sim_type IN ('fisica', 'digital'));

CREATE INDEX IF NOT EXISTS devices_debt_pending_idx ON devices (store_id)
    WHERE debt_pending AND deleted_at IS NULL;
