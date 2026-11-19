-- ============================================================================
-- MONSTER · Operación extendida (2026-11-03)
-- 1. Mantenimientos externos, garantías de equipos que no estaban en el
--    inventario y factura de reparación.
-- 2. Plante separado de equipos y accesorios, movimientos de capital y
--    gastos/deudas personales.
-- 3. Obsequios, deuda pendiente por ítem, multi-transferencia y cierre de
--    deudas del día.
-- 4. SKU y código de barras automáticos para equipos y productos.
-- 5. Portátiles: categoría, marcas/modelos editables y ficha técnica.
-- ============================================================================

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. Equipos: SKU, código de barras y ficha técnica de portátiles
-- ---------------------------------------------------------------------------
ALTER TABLE devices ADD COLUMN IF NOT EXISTS sku VARCHAR(60);
ALTER TABLE devices ADD COLUMN IF NOT EXISTS barcode VARCHAR(60);
ALTER TABLE devices ADD COLUMN IF NOT EXISTS serial_number VARCHAR(120);
ALTER TABLE devices ADD COLUMN IF NOT EXISTS processor VARCHAR(120);
ALTER TABLE devices ADD COLUMN IF NOT EXISTS ram_gb INTEGER;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS storage_gb INTEGER;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS screen_inches NUMERIC(4,1);

ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_imei_chk;
ALTER TABLE devices
    ADD CONSTRAINT devices_imei_chk
    CHECK (imei ~ '^[0-9]{15}$' OR imei ~ '^(TAB|REL|LAP)-[0-9]{6}$');

ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_ram_chk;
ALTER TABLE devices
    ADD CONSTRAINT devices_ram_chk CHECK (ram_gb IS NULL OR ram_gb > 0);
ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_storage_chk;
ALTER TABLE devices
    ADD CONSTRAINT devices_storage_chk CHECK (storage_gb IS NULL OR storage_gb > 0);
ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_screen_chk;
ALTER TABLE devices
    ADD CONSTRAINT devices_screen_chk CHECK (screen_inches IS NULL OR screen_inches > 0);

CREATE UNIQUE INDEX IF NOT EXISTS devices_sku_unique
    ON devices (upper(sku)) WHERE deleted_at IS NULL AND sku IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS devices_barcode_unique
    ON devices (barcode) WHERE deleted_at IS NULL AND barcode IS NOT NULL;

-- Consecutivos de SKU y código de barras compartidos por equipos y productos.
CREATE TABLE IF NOT EXISTS code_sequences (
    code_type   VARCHAR(20) PRIMARY KEY,
    next_number BIGINT      NOT NULL DEFAULT 1,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT code_sequences_next_chk CHECK (next_number >= 1)
);

INSERT INTO code_sequences (code_type, next_number)
VALUES ('sku', 1), ('barcode', 1)
ON CONFLICT (code_type) DO NOTHING;

-- Marcas y modelos editables (hoy se usan para portátiles).
CREATE TABLE IF NOT EXISTS device_catalog_options (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind        VARCHAR(20)  NOT NULL DEFAULT 'laptop',
    option_type VARCHAR(20)  NOT NULL,
    brand       VARCHAR(80),
    name        VARCHAR(120) NOT NULL,
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at  TIMESTAMPTZ,
    CONSTRAINT device_catalog_options_type_chk CHECK (option_type IN ('brand', 'model')),
    CONSTRAINT device_catalog_options_name_chk CHECK (btrim(name) <> '')
);

CREATE UNIQUE INDEX IF NOT EXISTS device_catalog_options_unique
    ON device_catalog_options (kind, option_type, lower(name), coalesce(lower(brand), ''))
    WHERE deleted_at IS NULL;

-- ---------------------------------------------------------------------------
-- 2. Mantenimientos externos y garantías de equipos no registrados
-- ---------------------------------------------------------------------------
ALTER TABLE maintenance_orders ALTER COLUMN device_id DROP NOT NULL;
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS is_external BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS customer_name VARCHAR(150);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS customer_phone VARCHAR(30);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS customer_document VARCHAR(30);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS external_brand VARCHAR(80);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS external_model VARCHAR(120);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS external_serial VARCHAR(120);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS serial_kind VARCHAR(20) NOT NULL DEFAULT 'imei';
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS customer_charge NUMERIC(12,2) NOT NULL DEFAULT 0;
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS payment_method VARCHAR(20);
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS cash_movement_id BIGINT;
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS warranty_intake BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE maintenance_orders ADD COLUMN IF NOT EXISTS added_to_inventory BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE maintenance_orders DROP CONSTRAINT IF EXISTS maintenance_customer_charge_chk;
ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_customer_charge_chk CHECK (customer_charge >= 0);
ALTER TABLE maintenance_orders DROP CONSTRAINT IF EXISTS maintenance_serial_kind_chk;
ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_serial_kind_chk
    CHECK (serial_kind IN ('imei', 'serial', 'codigo'));
ALTER TABLE maintenance_orders DROP CONSTRAINT IF EXISTS maintenance_payment_chk;
ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_payment_chk
    CHECK (payment_method IS NULL OR payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto'));
ALTER TABLE maintenance_orders DROP CONSTRAINT IF EXISTS maintenance_target_chk;
ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_target_chk CHECK (
        device_id IS NOT NULL
        OR (
            is_external
            AND customer_name IS NOT NULL AND btrim(customer_name) <> ''
            AND external_brand IS NOT NULL AND btrim(external_brand) <> ''
            AND external_model IS NOT NULL AND btrim(external_model) <> ''
            AND external_serial IS NOT NULL AND btrim(external_serial) <> ''
        )
    );
ALTER TABLE maintenance_orders DROP CONSTRAINT IF EXISTS maintenance_cash_movement_fk;
ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_cash_movement_fk
    FOREIGN KEY (cash_movement_id) REFERENCES cash_movements(id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS maintenance_external_idx
    ON maintenance_orders (store_id, is_external, status);

-- Tipos de reparación pedidos por la operación.
INSERT INTO repair_types (name, default_hours, description)
SELECT 'Cambio de flex', 6, 'Reemplazo del flex de carga, pantalla o botones'
WHERE NOT EXISTS (
    SELECT 1 FROM repair_types WHERE lower(name) = lower('Cambio de flex') AND deleted_at IS NULL
);

-- ---------------------------------------------------------------------------
-- 3. Ventas: obsequios y deuda pendiente por ítem
-- ---------------------------------------------------------------------------
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS is_gift BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS gift_value NUMERIC(12,2) NOT NULL DEFAULT 0;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS debt_pending BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE sale_items DROP CONSTRAINT IF EXISTS sale_items_gift_chk;
ALTER TABLE sale_items
    ADD CONSTRAINT sale_items_gift_chk CHECK (gift_value >= 0);
ALTER TABLE sale_items DROP CONSTRAINT IF EXISTS sale_items_gift_target_chk;
ALTER TABLE sale_items
    ADD CONSTRAINT sale_items_gift_target_chk CHECK (
        is_gift = FALSE OR catalog_product_id IS NOT NULL
    );

ALTER TABLE sales ADD COLUMN IF NOT EXISTS gift_total NUMERIC(12,2) NOT NULL DEFAULT 0;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS debt_pending_total NUMERIC(12,2) NOT NULL DEFAULT 0;

ALTER TABLE sales DROP CONSTRAINT IF EXISTS sales_gift_chk;
ALTER TABLE sales
    ADD CONSTRAINT sales_gift_chk CHECK (gift_total >= 0 AND debt_pending_total >= 0);

CREATE INDEX IF NOT EXISTS sale_items_gift_idx
    ON sale_items (sale_id) WHERE is_gift;
CREATE INDEX IF NOT EXISTS sale_items_debt_pending_idx
    ON sale_items (sale_id) WHERE debt_pending;

-- ---------------------------------------------------------------------------
-- 4. Plante separado: equipos y accesorios
-- ---------------------------------------------------------------------------
ALTER TABLE store_capital ADD COLUMN IF NOT EXISTS capital_type VARCHAR(20) NOT NULL DEFAULT 'equipos';
ALTER TABLE store_capital DROP CONSTRAINT IF EXISTS store_capital_type_chk;
ALTER TABLE store_capital
    ADD CONSTRAINT store_capital_type_chk CHECK (capital_type IN ('equipos', 'accesorios'));
DROP INDEX IF EXISTS store_capital_store_unique;
CREATE UNIQUE INDEX IF NOT EXISTS store_capital_store_type_unique
    ON store_capital (store_id, capital_type) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS capital_movements (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    capital_type    VARCHAR(20)  NOT NULL DEFAULT 'equipos',
    movement_type   VARCHAR(20)  NOT NULL,
    concept         VARCHAR(200) NOT NULL,
    amount          NUMERIC(12,2) NOT NULL,
    reference_type  VARCHAR(30),
    reference_id    BIGINT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT capital_movements_type_chk CHECK (movement_type IN ('ingreso', 'egreso', 'ajuste')),
    CONSTRAINT capital_movements_capital_chk CHECK (capital_type IN ('equipos', 'accesorios')),
    CONSTRAINT capital_movements_amount_chk CHECK (amount > 0),
    CONSTRAINT capital_movements_concept_chk CHECK (btrim(concept) <> '')
);

CREATE INDEX IF NOT EXISTS capital_movements_store_idx
    ON capital_movements (store_id, capital_type, created_at DESC);

CREATE TABLE IF NOT EXISTS personal_expenses (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    description     VARCHAR(200) NOT NULL,
    observation     TEXT,
    amount          NUMERIC(12,2) NOT NULL,
    expense_date    DATE         NOT NULL DEFAULT CURRENT_DATE,
    affects_plante  BOOLEAN      NOT NULL DEFAULT FALSE,
    capital_type    VARCHAR(20)  NOT NULL DEFAULT 'equipos',
    cash_movement_id BIGINT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT personal_expenses_amount_chk CHECK (amount > 0),
    CONSTRAINT personal_expenses_capital_chk CHECK (capital_type IN ('equipos', 'accesorios')),
    CONSTRAINT personal_expenses_description_chk CHECK (btrim(description) <> ''),
    CONSTRAINT personal_expenses_cash_fk
        FOREIGN KEY (cash_movement_id) REFERENCES cash_movements(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS personal_expenses_store_idx
    ON personal_expenses (store_id, expense_date DESC) WHERE deleted_at IS NULL;

-- ---------------------------------------------------------------------------
-- 5. Cierre de deudas del día
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS debt_closings (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    business_date   DATE         NOT NULL,
    total_amount    NUMERIC(12,2) NOT NULL DEFAULT 0,
    paid_amount     NUMERIC(12,2) NOT NULL DEFAULT 0,
    pending_amount  NUMERIC(12,2) NOT NULL DEFAULT 0,
    notes           TEXT,
    status          VARCHAR(20)  NOT NULL DEFAULT 'cuadrada',
    closed_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT debt_closings_money_chk CHECK (
        total_amount >= 0 AND paid_amount >= 0 AND pending_amount >= 0
    ),
    CONSTRAINT debt_closings_status_chk CHECK (status IN ('abierta', 'cuadrada')),
    CONSTRAINT debt_closings_unique UNIQUE (store_id, business_date)
);

CREATE INDEX IF NOT EXISTS debt_closings_store_idx
    ON debt_closings (store_id, business_date DESC);

-- ---------------------------------------------------------------------------
-- 6. Portátiles: categoría y marcas/modelos iniciales
-- ---------------------------------------------------------------------------
INSERT INTO categories (name, description, control_type, allows_used, has_battery, has_memory)
SELECT 'Portátiles', 'Portátiles nuevos y usados controlados por código interno o serial', 'serializado', TRUE, TRUE, TRUE
WHERE NOT EXISTS (
    SELECT 1 FROM categories WHERE lower(name) = lower('Portátiles') AND deleted_at IS NULL
);

INSERT INTO device_catalog_options (kind, option_type, brand, name)
SELECT 'laptop', 'brand', NULL, value
FROM (VALUES
    ('Apple MacBook'), ('Lenovo'), ('HP'), ('Dell'), ('Asus'), ('Acer'),
    ('MSI'), ('Samsung'), ('Huawei'), ('Microsoft Surface'), ('Gigabyte'), ('LG')
) AS brands(value)
WHERE NOT EXISTS (
    SELECT 1 FROM device_catalog_options o
    WHERE o.kind = 'laptop' AND o.option_type = 'brand'
      AND lower(o.name) = lower(brands.value) AND o.deleted_at IS NULL
);

INSERT INTO device_catalog_options (kind, option_type, brand, name)
SELECT 'laptop', 'model', brand, name
FROM (VALUES
    ('Lenovo', 'IdeaPad'), ('Lenovo', 'ThinkPad'), ('Lenovo', 'Legion'), ('Lenovo', 'LOQ'),
    ('HP', 'Pavilion'), ('HP', 'Victus'), ('HP', 'Omen'), ('HP', 'EliteBook'),
    ('Dell', 'Inspiron'), ('Dell', 'Latitude'), ('Dell', 'XPS'), ('Dell', 'Alienware'),
    ('Asus', 'Vivobook'), ('Asus', 'Zenbook'), ('Asus', 'ROG'), ('Asus', 'TUF'),
    ('Acer', 'Aspire'), ('Acer', 'Nitro'), ('Acer', 'Predator'), ('Acer', 'Swift')
) AS models(brand, name)
WHERE NOT EXISTS (
    SELECT 1 FROM device_catalog_options o
    WHERE o.kind = 'laptop' AND o.option_type = 'model'
      AND lower(o.brand) = lower(models.brand) AND lower(o.name) = lower(models.name)
      AND o.deleted_at IS NULL
);

-- Trigger de updated_at para las tablas nuevas.
DROP TRIGGER IF EXISTS trg_device_catalog_options_updated_at ON device_catalog_options;
CREATE TRIGGER trg_device_catalog_options_updated_at
    BEFORE UPDATE ON device_catalog_options
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
DROP TRIGGER IF EXISTS trg_personal_expenses_updated_at ON personal_expenses;
CREATE TRIGGER trg_personal_expenses_updated_at
    BEFORE UPDATE ON personal_expenses
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
DROP TRIGGER IF EXISTS trg_debt_closings_updated_at ON debt_closings;
CREATE TRIGGER trg_debt_closings_updated_at
    BEFORE UPDATE ON debt_closings
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

COMMIT;
