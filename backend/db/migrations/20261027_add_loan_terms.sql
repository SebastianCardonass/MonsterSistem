-- ---------------------------------------------------------------------------
-- Préstamos a persona como ventas a crédito: plazo, vencimiento y cobro.
-- Migración idempotente para PostgreSQL 16.
-- ---------------------------------------------------------------------------

ALTER TABLE loans
    ADD COLUMN IF NOT EXISTS due_date          TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS term_days         INTEGER,
    ADD COLUMN IF NOT EXISTS total             NUMERIC(12,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS paid_at           TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS payment_method    VARCHAR(20),
    ADD COLUMN IF NOT EXISTS payment_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS sale_id           BIGINT REFERENCES sales(id) ON DELETE RESTRICT;

ALTER TABLE loan_items
    ADD COLUMN IF NOT EXISTS unit_price NUMERIC(12,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS unit_cost  NUMERIC(12,2) NOT NULL DEFAULT 0;

ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_status_chk;
ALTER TABLE loans
    ADD CONSTRAINT loans_status_chk CHECK (
        status IN ('pendiente_recepcion', 'abierto', 'pagado', 'devuelto', 'vendido', 'cancelado')
    );

ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_term_chk;
ALTER TABLE loans
    ADD CONSTRAINT loans_term_chk CHECK (term_days IS NULL OR term_days > 0);

ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_total_chk;
ALTER TABLE loans
    ADD CONSTRAINT loans_total_chk CHECK (total >= 0);

ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_payment_chk;
ALTER TABLE loans
    ADD CONSTRAINT loans_payment_chk CHECK (
        payment_method IS NULL
        OR payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')
    );

ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_paid_chk;
ALTER TABLE loans
    ADD CONSTRAINT loans_paid_chk CHECK (
        status <> 'pagado'
        OR (paid_at IS NOT NULL AND sale_id IS NOT NULL AND payment_method IS NOT NULL)
    );

ALTER TABLE loan_items DROP CONSTRAINT IF EXISTS loan_items_price_chk;
ALTER TABLE loan_items
    ADD CONSTRAINT loan_items_price_chk CHECK (unit_price >= 0 AND unit_cost >= 0);

CREATE INDEX IF NOT EXISTS loans_due_idx
    ON loans (due_date)
    WHERE status IN ('abierto', 'pendiente_recepcion');

CREATE INDEX IF NOT EXISTS loans_sale_idx
    ON loans (sale_id)
    WHERE sale_id IS NOT NULL;

-- Datos previos: a los préstamos a persona sin plazo se les asigna 7 días.
UPDATE loans
SET term_days = COALESCE(term_days, 7),
    due_date = COALESCE(due_date, loan_date + INTERVAL '7 days')
WHERE loan_type = 'persona';
