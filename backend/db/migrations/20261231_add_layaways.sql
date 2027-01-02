-- 2026-12-31: Apartados. El equipo queda reservado una semana. Si se vence, el
-- equipo vuelve a estar disponible y el abono no se devuelve: queda como saldo
-- para accesorios. El saldo usado se calcula con las ventas completadas.

CREATE TABLE IF NOT EXISTS layaways (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id                BIGINT        NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    device_id               BIGINT        NOT NULL REFERENCES devices(id) ON DELETE RESTRICT,
    person_id               BIGINT        NOT NULL REFERENCES people(id) ON DELETE RESTRICT,
    agreed_price            NUMERIC(12,2) NOT NULL,
    deposit_amount          NUMERIC(12,2) NOT NULL,
    payment_method          VARCHAR(20)   NOT NULL,
    payment_breakdown       JSONB         NOT NULL DEFAULT '{}'::jsonb,
    trade_in_description    VARCHAR(200),
    trade_in_value          NUMERIC(12,2) NOT NULL DEFAULT 0,
    notes                   TEXT,
    status                  VARCHAR(20)   NOT NULL DEFAULT 'activo',
    expires_at              TIMESTAMPTZ   NOT NULL,
    sale_id                 BIGINT        REFERENCES sales(id) ON DELETE RESTRICT,
    closed_at               TIMESTAMPTZ,
    closed_by               BIGINT        REFERENCES users(id) ON DELETE RESTRICT,
    close_reason            VARCHAR(300),
    created_by              BIGINT        NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT layaways_status_chk CHECK (
        status IN ('activo', 'completado', 'vencido', 'cancelado', 'anulado')
    ),
    CONSTRAINT layaways_payment_chk CHECK (
        payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')
    ),
    CONSTRAINT layaways_money_chk CHECK (
        deposit_amount > 0 AND trade_in_value >= 0
        AND deposit_amount + trade_in_value <= agreed_price
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS layaways_active_device_unique
    ON layaways (device_id) WHERE status = 'activo';
CREATE INDEX IF NOT EXISTS layaways_store_idx ON layaways (store_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS layaways_expires_idx ON layaways (expires_at) WHERE status = 'activo';

DROP TRIGGER IF EXISTS trg_layaways_updated_at ON layaways;
CREATE TRIGGER trg_layaways_updated_at BEFORE UPDATE ON layaways FOR EACH ROW EXECUTE FUNCTION set_updated_at();

ALTER TABLE sales
    ADD COLUMN IF NOT EXISTS layaway_id BIGINT REFERENCES layaways(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS deposit_total NUMERIC(12,2) NOT NULL DEFAULT 0;

ALTER TABLE sales DROP CONSTRAINT IF EXISTS sales_deposit_chk;
ALTER TABLE sales ADD CONSTRAINT sales_deposit_chk CHECK (deposit_total >= 0);
CREATE INDEX IF NOT EXISTS sales_layaway_idx ON sales (layaway_id) WHERE layaway_id IS NOT NULL;

ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_status_chk;
ALTER TABLE devices ADD CONSTRAINT devices_status_chk
    CHECK (status IN ('en_stock', 'apartado', 'en_servicio', 'prestado', 'vendido'));
