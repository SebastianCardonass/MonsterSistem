-- 2026-11-07: Gastos del negocio y deudas del negocio en el Plante.
-- Convierte y extiende personal_expenses para soportar:
-- 1. Gastos directos (expense_type = 'gasto')
-- 2. Deudas exclusivas del negocio (expense_type = 'deuda')
-- 3. Abonos a deudas mediante personal_expense_payments

ALTER TABLE personal_expenses
    ADD COLUMN IF NOT EXISTS expense_type VARCHAR(20) NOT NULL DEFAULT 'gasto',
    ADD COLUMN IF NOT EXISTS creditor_name VARCHAR(150),
    ADD COLUMN IF NOT EXISTS paid_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS due_date DATE,
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'pendiente';

-- Actualizar registros existentes para que sean 'gasto' con status 'pagado' y paid_amount = amount
UPDATE personal_expenses
SET expense_type = 'gasto',
    paid_amount = amount,
    status = 'pagado'
WHERE expense_type IS NULL OR expense_type = 'gasto';

-- Tabla para el historial de abonos a las deudas del negocio
CREATE TABLE IF NOT EXISTS personal_expense_payments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    expense_id BIGINT NOT NULL REFERENCES personal_expenses(id) ON DELETE CASCADE,
    store_id BIGINT NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    payment_method VARCHAR(20) NOT NULL DEFAULT 'efectivo',
    payment_date DATE NOT NULL DEFAULT CURRENT_DATE,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS personal_expense_payments_expense_idx
    ON personal_expense_payments (expense_id);
CREATE INDEX IF NOT EXISTS personal_expense_payments_store_idx
    ON personal_expense_payments (store_id, payment_date DESC);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'monster_user') THEN
        GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO monster_user;
        GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO monster_user;
        ALTER TABLE personal_expense_payments OWNER TO monster_user;
    END IF;
END
$$;
