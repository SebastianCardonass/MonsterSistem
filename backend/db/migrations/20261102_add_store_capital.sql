-- 2026-11-02: Plante fijado por tienda (capital de trabajo en dinero).
-- El administrador fija un monto base cuando ya cargó todo el inventario; a
-- partir de esa fecha el programa mueve el plante con las compras pagadas,
-- las ventas y los abonos de deuda, y compara contra la caja real.

CREATE TABLE IF NOT EXISTS store_capital (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT        NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    base_amount     NUMERIC(12,2) NOT NULL,
    fixed_by        BIGINT        REFERENCES users(id) ON DELETE RESTRICT,
    fixed_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    notes           TEXT,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT store_capital_amount_chk CHECK (base_amount >= 0)
);

CREATE UNIQUE INDEX IF NOT EXISTS store_capital_store_unique
    ON store_capital (store_id) WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS store_capital_fixed_at_idx ON store_capital (fixed_at DESC);

DROP TRIGGER IF EXISTS trg_store_capital_updated_at ON store_capital;
CREATE TRIGGER trg_store_capital_updated_at
    BEFORE UPDATE ON store_capital
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
