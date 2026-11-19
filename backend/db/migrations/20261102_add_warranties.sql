-- ---------------------------------------------------------------------------
-- Módulo de garantías: reclamos sobre equipos vendidos y cambio por equipo
-- del inventario. Migración idempotente para PostgreSQL 16.
-- ---------------------------------------------------------------------------

ALTER TABLE device_events DROP CONSTRAINT IF EXISTS device_events_type_chk;
ALTER TABLE device_events ADD CONSTRAINT device_events_type_chk CHECK (event_type IN (
    'ingreso', 'compra', 'etiqueta', 'servicio', 'retorno', 'contacto',
    'prestamo', 'recepcion', 'devolucion', 'venta', 'anulacion',
    'ajuste', 'cambio_estado', 'reingreso', 'garantia', 'otro'
));

CREATE TABLE IF NOT EXISTS warranty_claims (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id                BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    claim_number            VARCHAR(30)  NOT NULL,
    sale_id                 BIGINT       NOT NULL REFERENCES sales(id) ON DELETE RESTRICT,
    sale_item_id            BIGINT       REFERENCES sale_items(id) ON DELETE RESTRICT,
    device_id               BIGINT       NOT NULL REFERENCES devices(id) ON DELETE RESTRICT,
    person_id               BIGINT       REFERENCES people(id) ON DELETE RESTRICT,
    customer_name           VARCHAR(150) NOT NULL,
    reported_fault          VARCHAR(300) NOT NULL,
    status                  VARCHAR(20)  NOT NULL DEFAULT 'recibida',
    outcome                 VARCHAR(20),
    replacement_device_id   BIGINT REFERENCES devices(id) ON DELETE RESTRICT,
    credit_value            NUMERIC(12,2) NOT NULL DEFAULT 0,
    exchange_value          NUMERIC(12,2) NOT NULL DEFAULT 0,
    difference              NUMERIC(12,2) GENERATED ALWAYS AS (GREATEST(exchange_value - credit_value, 0)) STORED,
    payment_method          VARCHAR(20),
    payment_breakdown       JSONB        NOT NULL DEFAULT '{}'::jsonb,
    cash_movement_id        BIGINT REFERENCES cash_movements(id) ON DELETE RESTRICT,
    warranty_days           INTEGER      NOT NULL DEFAULT 365,
    warranty_expires_on     DATE,
    notes                   TEXT,
    received_at             TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    resolved_at             TIMESTAMPTZ,
    closed_at               TIMESTAMPTZ,
    created_by              BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at              TIMESTAMPTZ,
    CONSTRAINT warranty_claims_number_unique UNIQUE (store_id, claim_number),
    CONSTRAINT warranty_claims_status_chk CHECK (
        status IN ('recibida', 'en_reparacion', 'lista', 'entregado', 'cambiado', 'anulado')
    ),
    CONSTRAINT warranty_claims_outcome_chk CHECK (
        outcome IS NULL OR outcome IN ('reparado', 'cambiado', 'anulado')
    ),
    CONSTRAINT warranty_claims_days_chk CHECK (warranty_days > 0),
    CONSTRAINT warranty_claims_money_chk CHECK (credit_value >= 0 AND exchange_value >= 0),
    CONSTRAINT warranty_claims_payment_chk CHECK (
        payment_method IS NULL
        OR payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')
    ),
    CONSTRAINT warranty_claims_difference_chk CHECK (difference = 0 OR payment_method IS NOT NULL),
    CONSTRAINT warranty_claims_change_chk CHECK (
        status <> 'cambiado'
        OR (replacement_device_id IS NOT NULL AND resolved_at IS NOT NULL)
    ),
    CONSTRAINT warranty_claims_same_device_chk CHECK (
        replacement_device_id IS NULL OR replacement_device_id <> device_id
    ),
    CONSTRAINT warranty_claims_closed_chk CHECK (
        status IN ('entregado', 'cambiado', 'anulado') OR closed_at IS NULL
    ),
    CONSTRAINT warranty_claims_customer_chk CHECK (btrim(customer_name) <> ''),
    CONSTRAINT warranty_claims_fault_chk CHECK (btrim(reported_fault) <> '')
);

CREATE INDEX IF NOT EXISTS warranty_claims_store_created_idx
    ON warranty_claims (store_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS warranty_claims_status_idx
    ON warranty_claims (store_id, status) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS warranty_claims_device_idx
    ON warranty_claims (device_id) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS warranty_claims_sale_idx
    ON warranty_claims (sale_id);
CREATE UNIQUE INDEX IF NOT EXISTS warranty_claims_open_device_unique
    ON warranty_claims (device_id)
    WHERE status IN ('recibida', 'en_reparacion', 'lista') AND deleted_at IS NULL;

DROP TRIGGER IF EXISTS trg_warranty_claims_updated_at ON warranty_claims;
CREATE TRIGGER trg_warranty_claims_updated_at
    BEFORE UPDATE ON warranty_claims
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
