-- ---------------------------------------------------------------------------
-- Deudas por objeto de inventario y abonos individuales.
-- Migración idempotente para PostgreSQL 16.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS debts (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id            BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    device_id           BIGINT REFERENCES devices(id) ON DELETE RESTRICT,
    catalog_product_id  BIGINT REFERENCES catalog_products(id) ON DELETE RESTRICT,
    purchase_id         BIGINT REFERENCES purchases(id) ON DELETE RESTRICT,
    creditor_person_id  BIGINT REFERENCES people(id) ON DELETE RESTRICT,
    creditor_name       VARCHAR(150) NOT NULL,
    description         VARCHAR(200) NOT NULL,
    total_amount        NUMERIC(12,2) NOT NULL,
    paid_amount         NUMERIC(12,2) NOT NULL DEFAULT 0,
    balance             NUMERIC(12,2) GENERATED ALWAYS AS (total_amount - paid_amount) STORED,
    due_date            DATE,
    notes               TEXT,
    created_by          BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ,
    CONSTRAINT debts_target_chk CHECK (device_id IS NULL OR catalog_product_id IS NULL),
    CONSTRAINT debts_money_chk CHECK (
        total_amount > 0 AND paid_amount >= 0 AND paid_amount <= total_amount
    ),
    CONSTRAINT debts_creditor_chk CHECK (btrim(creditor_name) <> ''),
    CONSTRAINT debts_description_chk CHECK (btrim(description) <> '')
);

CREATE INDEX IF NOT EXISTS debts_store_created_idx
    ON debts (store_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS debts_balance_idx
    ON debts (store_id, balance) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS debts_device_idx
    ON debts (device_id) WHERE device_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS debts_product_idx
    ON debts (catalog_product_id) WHERE catalog_product_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS debts_person_idx
    ON debts (creditor_person_id) WHERE creditor_person_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS debts_purchase_idx
    ON debts (purchase_id) WHERE purchase_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS debt_payments (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    debt_id             BIGINT       NOT NULL REFERENCES debts(id) ON DELETE RESTRICT,
    store_id            BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    amount              NUMERIC(12,2) NOT NULL,
    payment_method      VARCHAR(20)  NOT NULL DEFAULT 'efectivo',
    notes               TEXT,
    cash_movement_id    BIGINT REFERENCES cash_movements(id) ON DELETE RESTRICT,
    user_id             BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT debt_payments_amount_chk CHECK (amount > 0),
    CONSTRAINT debt_payments_payment_chk CHECK (
        payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')
    )
);

CREATE INDEX IF NOT EXISTS debt_payments_debt_idx
    ON debt_payments (debt_id, created_at DESC);
CREATE INDEX IF NOT EXISTS debt_payments_store_idx
    ON debt_payments (store_id, created_at DESC);

DROP TRIGGER IF EXISTS trg_debts_updated_at ON debts;
CREATE TRIGGER trg_debts_updated_at
    BEFORE UPDATE ON debts
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
