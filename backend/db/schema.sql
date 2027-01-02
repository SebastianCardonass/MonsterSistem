-- ============================================================================
-- MONSTER - Esquema PostgreSQL 16
-- Ejecutable desde cero: elimina y vuelve a crear todas las tablas.
-- Dinero: NUMERIC(12,2) | Fechas: TIMESTAMPTZ | IDs: BIGINT IDENTITY
-- Borrado lógico: deleted_at. El historial (device_events / audit_log) nunca
-- se elimina desde la aplicación.
-- ============================================================================

BEGIN;

-- ---------------------------------------------------------------------------
-- Limpieza ordenada (hijas primero)
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS whatsapp_messages CASCADE;
DROP TABLE IF EXISTS whatsapp_links CASCADE;
DROP TABLE IF EXISTS debt_closings CASCADE;
DROP TABLE IF EXISTS personal_expenses CASCADE;
DROP TABLE IF EXISTS capital_movements CASCADE;
DROP TABLE IF EXISTS device_catalog_options CASCADE;
DROP TABLE IF EXISTS code_sequences CASCADE;
DROP TABLE IF EXISTS store_capital CASCADE;
DROP TABLE IF EXISTS audit_log CASCADE;
DROP TABLE IF EXISTS alerts_state CASCADE;
DROP TABLE IF EXISTS warranty_claims CASCADE;
DROP TABLE IF EXISTS debt_payments CASCADE;
DROP TABLE IF EXISTS debts CASCADE;
DROP TABLE IF EXISTS cash_movements CASCADE;
DROP TABLE IF EXISTS cash_closings CASCADE;
DROP TABLE IF EXISTS cash_openings CASCADE;
DROP TABLE IF EXISTS device_events CASCADE;
DROP TABLE IF EXISTS loan_items CASCADE;
DROP TABLE IF EXISTS loans CASCADE;
DROP TABLE IF EXISTS maintenance_orders CASCADE;
DROP TABLE IF EXISTS repair_types CASCADE;
DROP TABLE IF EXISTS technicians CASCADE;
DROP TABLE IF EXISTS sale_items CASCADE;
DROP TABLE IF EXISTS sales CASCADE;
DROP TABLE IF EXISTS purchase_items CASCADE;
DROP TABLE IF EXISTS purchases CASCADE;
DROP TABLE IF EXISTS stock_movements CASCADE;
DROP TABLE IF EXISTS stock_levels CASCADE;
DROP TABLE IF EXISTS invoice_sequences CASCADE;
DROP TABLE IF EXISTS settings CASCADE;
DROP TABLE IF EXISTS devices CASCADE;
DROP TABLE IF EXISTS catalog_products CASCADE;
DROP TABLE IF EXISTS categories CASCADE;
DROP TABLE IF EXISTS people CASCADE;
DROP TABLE IF EXISTS user_stores CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS stores CASCADE;

DROP FUNCTION IF EXISTS set_updated_at() CASCADE;

-- ---------------------------------------------------------------------------
-- Núcleo: tiendas y usuarios
-- ---------------------------------------------------------------------------
CREATE TABLE stores (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name            VARCHAR(120) NOT NULL,
    code            VARCHAR(10)  NOT NULL,
    address         VARCHAR(200),
    phone           VARCHAR(30),
    email           VARCHAR(150),
    timezone        VARCHAR(60)  NOT NULL DEFAULT 'America/Bogota',
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    inventory_without_expense BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT stores_name_chk CHECK (btrim(name) <> ''),
    CONSTRAINT stores_code_chk CHECK (code ~ '^[A-Z0-9]{2,10}$')
);

CREATE UNIQUE INDEX stores_code_unique ON stores (code) WHERE deleted_at IS NULL;

CREATE TABLE users (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT REFERENCES stores(id) ON DELETE RESTRICT,
    full_name       VARCHAR(150) NOT NULL,
    email           VARCHAR(150) NOT NULL,
    password_hash   TEXT         NOT NULL,
    role            VARCHAR(25)  NOT NULL,
    phone           VARCHAR(30),
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    can_personal_expenses BOOLEAN  NOT NULL DEFAULT FALSE,
    can_delete_devices BOOLEAN     NOT NULL DEFAULT FALSE,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT users_role_chk CHECK (role IN ('superadministrador', 'administrador', 'vendedor')),
    CONSTRAINT users_role_store_chk CHECK (
        (role = 'superadministrador' AND store_id IS NULL)
        OR (role <> 'superadministrador' AND store_id IS NOT NULL)
    ),
    CONSTRAINT users_name_chk CHECK (btrim(full_name) <> '')
);

CREATE UNIQUE INDEX users_email_unique ON users (lower(email)) WHERE deleted_at IS NULL;
CREATE INDEX users_store_idx ON users (store_id, role) WHERE deleted_at IS NULL;

-- Tiendas adicionales de un administrador (la principal es users.store_id)
CREATE TABLE user_stores (
    user_id     BIGINT      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    store_id    BIGINT      NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, store_id)
);

CREATE INDEX user_stores_store_idx ON user_stores (store_id);

-- Personas (vendedores de usados, compradores, prestatarios)
CREATE TABLE people (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Tienda dueña del cliente. NULL = proveedor compartido entre tiendas.
    store_id        BIGINT       REFERENCES stores(id) ON DELETE RESTRICT,
    document_type   VARCHAR(5)   NOT NULL DEFAULT 'CC',
    document_number VARCHAR(20)  NOT NULL,
    first_name      VARCHAR(100) NOT NULL,
    last_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(150),
    phone           VARCHAR(30),
    address         VARCHAR(200),
    notes           TEXT,
    is_supplier     BOOLEAN      NOT NULL DEFAULT FALSE,
    is_customer     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT people_document_type_chk CHECK (document_type IN ('CC', 'CE', 'NIT', 'PAS')),
    CONSTRAINT people_document_chk CHECK (btrim(document_number) <> ''),
    CONSTRAINT people_name_chk CHECK (btrim(first_name) <> '' AND btrim(last_name) <> '')
);

CREATE UNIQUE INDEX people_store_document_unique
    ON people (store_id, document_number) WHERE store_id IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX people_shared_document_unique
    ON people (document_number) WHERE store_id IS NULL AND deleted_at IS NULL;
CREATE INDEX people_name_idx ON people (lower(first_name), lower(last_name));
CREATE INDEX people_is_supplier_idx ON people (is_supplier) WHERE deleted_at IS NULL;
CREATE INDEX people_is_customer_idx ON people (is_customer) WHERE deleted_at IS NULL;

-- ---------------------------------------------------------------------------
-- Catálogo
-- ---------------------------------------------------------------------------
CREATE TABLE categories (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    description     TEXT,
    control_type    VARCHAR(20)  NOT NULL,
    allows_used     BOOLEAN      NOT NULL DEFAULT FALSE,
    has_battery     BOOLEAN      NOT NULL DEFAULT FALSE,
    has_memory      BOOLEAN      NOT NULL DEFAULT FALSE,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT categories_control_chk CHECK (control_type IN ('serializado', 'por_cantidad')),
    CONSTRAINT categories_name_chk CHECK (btrim(name) <> '')
);

CREATE UNIQUE INDEX categories_name_unique ON categories (lower(name)) WHERE deleted_at IS NULL;

CREATE TABLE catalog_products (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_id     BIGINT       NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    name            VARCHAR(150) NOT NULL,
    brand           VARCHAR(80),
    sku             VARCHAR(60)  NOT NULL,
    barcode         VARCHAR(60)  NOT NULL,
    suggested_price NUMERIC(12,2) NOT NULL DEFAULT 0,
    cost            NUMERIC(12,2) NOT NULL DEFAULT 0,
    attributes      JSONB        NOT NULL DEFAULT '{}'::jsonb,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT catalog_products_prices_chk CHECK (suggested_price >= 0 AND cost >= 0),
    CONSTRAINT catalog_products_name_chk CHECK (btrim(name) <> ''),
    CONSTRAINT catalog_products_sku_chk CHECK (btrim(sku) <> ''),
    CONSTRAINT catalog_products_barcode_chk CHECK (btrim(barcode) <> '')
);

CREATE UNIQUE INDEX catalog_products_sku_unique ON catalog_products (upper(sku)) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX catalog_products_barcode_unique ON catalog_products (barcode) WHERE deleted_at IS NULL;
CREATE INDEX catalog_products_category_idx ON catalog_products (category_id) WHERE deleted_at IS NULL;

CREATE TABLE devices (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    imei            VARCHAR(15)  NOT NULL,
    category_id     BIGINT       NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    brand           VARCHAR(80)  NOT NULL,
    model           VARCHAR(120) NOT NULL,
    color           VARCHAR(60),
    memory_gb       INTEGER,
    battery_percent INTEGER,
    condition       VARCHAR(20)  NOT NULL,
    observations    TEXT,
    purchase_price  NUMERIC(12,2) NOT NULL DEFAULT 0,
    sale_price      NUMERIC(12,2) NOT NULL DEFAULT 0,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    status          VARCHAR(20)  NOT NULL DEFAULT 'en_stock',
    repair_pending  BOOLEAN      NOT NULL DEFAULT FALSE,
    repair_type_id  BIGINT,
    sim_type        VARCHAR(10)  CHECK (sim_type IS NULL OR sim_type IN ('fisica', 'digital')),
    debt_pending    BOOLEAN      NOT NULL DEFAULT FALSE,
    skip_expense    BOOLEAN      NOT NULL DEFAULT FALSE,
    cost_pending    BOOLEAN      NOT NULL DEFAULT FALSE,
    repair_cost     NUMERIC(12,2) NOT NULL DEFAULT 0,
    supplier_id     BIGINT REFERENCES people(id) ON DELETE SET NULL,
    supplier_name   VARCHAR(150),
    sku             VARCHAR(60),
    barcode         VARCHAR(60),
    serial_number   VARCHAR(120),
    processor       VARCHAR(120),
    ram_gb          INTEGER,
    storage_gb      INTEGER,
    screen_inches   NUMERIC(4,1),
    photos_requested_at TIMESTAMPTZ,
    warnings        TEXT[]       NOT NULL DEFAULT '{}',
    created_by      BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    deleted_by      BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    delete_reason   TEXT,
    delete_keeps_expense BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT devices_imei_chk CHECK (imei ~ '^[0-9]{15}$' OR imei ~ '^(TAB|REL|LAP)-[0-9]{6}$'),
    CONSTRAINT devices_condition_chk CHECK (condition IN ('nuevo', 'exhibicion', 'recibido')),
    CONSTRAINT devices_status_chk CHECK (status IN ('en_stock', 'apartado', 'en_servicio', 'prestado', 'vendido')),
    CONSTRAINT devices_prices_chk CHECK (purchase_price >= 0 AND sale_price >= 0),
    CONSTRAINT devices_battery_chk CHECK (battery_percent IS NULL OR battery_percent BETWEEN 0 AND 100),
    CONSTRAINT devices_memory_chk CHECK (memory_gb IS NULL OR memory_gb > 0),
    CONSTRAINT devices_ram_chk CHECK (ram_gb IS NULL OR ram_gb > 0),
    CONSTRAINT devices_storage_chk CHECK (storage_gb IS NULL OR storage_gb > 0),
    CONSTRAINT devices_screen_chk CHECK (screen_inches IS NULL OR screen_inches > 0),
    CONSTRAINT devices_brand_chk CHECK (btrim(brand) <> ''),
    CONSTRAINT devices_model_chk CHECK (btrim(model) <> ''),
    CONSTRAINT devices_warnings_chk CHECK (warnings <@ ARRAY['camara', 'pantalla', 'bateria', 'face_id']::TEXT[])
);

CREATE UNIQUE INDEX devices_imei_unique ON devices (imei) WHERE deleted_at IS NULL;
CREATE INDEX devices_imei_idx ON devices (imei);
CREATE UNIQUE INDEX devices_sku_unique ON devices (upper(sku))
    WHERE deleted_at IS NULL AND sku IS NOT NULL;
CREATE UNIQUE INDEX devices_barcode_unique ON devices (barcode)
    WHERE deleted_at IS NULL AND barcode IS NOT NULL;
CREATE INDEX devices_store_status_idx ON devices (store_id, status) WHERE deleted_at IS NULL;
CREATE INDEX devices_category_idx ON devices (category_id);
CREATE INDEX devices_supplier_id_idx ON devices (supplier_id) WHERE deleted_at IS NULL;
CREATE INDEX devices_repair_pending_idx ON devices (store_id)
    WHERE repair_pending AND deleted_at IS NULL;
CREATE INDEX devices_debt_pending_idx ON devices (store_id)
    WHERE debt_pending AND deleted_at IS NULL;
CREATE INDEX devices_cost_pending_idx ON devices (store_id)
    WHERE cost_pending AND deleted_at IS NULL;

CREATE INDEX devices_photos_requested_idx ON devices (store_id)
    WHERE photos_requested_at IS NOT NULL AND deleted_at IS NULL;

-- Fotos de equipos: se exigen al ingresar un equipo y se suben desde el celular.
CREATE TABLE device_photos (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id    BIGINT       NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    store_id     BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    object_key   VARCHAR(200) NOT NULL,
    url          TEXT         NOT NULL,
    content_type VARCHAR(40)  NOT NULL,
    size_bytes   INTEGER      NOT NULL,
    uploaded_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at   TIMESTAMPTZ,
    CONSTRAINT device_photos_type_chk CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp')),
    CONSTRAINT device_photos_size_chk CHECK (size_bytes > 0)
);

CREATE INDEX device_photos_device_idx ON device_photos (device_id) WHERE deleted_at IS NULL;

-- Vitrina pública: enlaces secretos por tienda para mostrar equipos a clientes.
CREATE TABLE vitrina_links (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id    BIGINT       NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    token       VARCHAR(64)  NOT NULL,
    label       VARCHAR(80),
    created_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    revoked_at  TIMESTAMPTZ,
    last_viewed_at TIMESTAMPTZ,
    view_count  INTEGER      NOT NULL DEFAULT 0,
    CONSTRAINT vitrina_links_token_chk CHECK (char_length(token) >= 32)
);

CREATE UNIQUE INDEX vitrina_links_token_unique ON vitrina_links (token);
CREATE INDEX vitrina_links_store_idx ON vitrina_links (store_id) WHERE revoked_at IS NULL;

-- Telegram: chats vinculados por administrador y updates ya procesados.
CREATE TABLE telegram_links (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chat_id           BIGINT,
    telegram_username VARCHAR(64),
    link_code         VARCHAR(40),
    code_expires_at   TIMESTAMPTZ,
    linked_at         TIMESTAMPTZ,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX telegram_links_user_unique ON telegram_links (user_id);
CREATE UNIQUE INDEX telegram_links_chat_unique ON telegram_links (chat_id) WHERE chat_id IS NOT NULL;
CREATE UNIQUE INDEX telegram_links_code_unique ON telegram_links (link_code) WHERE link_code IS NOT NULL;

CREATE TABLE telegram_updates (
    update_id   BIGINT PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- WhatsApp: administradores vinculados y mensajes ya procesados.
CREATE TABLE whatsapp_links (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    wa_user_id      VARCHAR(160),
    phone           VARCHAR(20),
    link_code       VARCHAR(40),
    code_expires_at TIMESTAMPTZ,
    linked_at       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX whatsapp_links_user_unique ON whatsapp_links (user_id);
CREATE UNIQUE INDEX whatsapp_links_wa_user_unique ON whatsapp_links (wa_user_id) WHERE wa_user_id IS NOT NULL;
CREATE UNIQUE INDEX whatsapp_links_code_unique ON whatsapp_links (link_code) WHERE link_code IS NOT NULL;

-- Meta reintenta un mensaje hasta por 7 días, esto evita responder dos veces.
CREATE TABLE whatsapp_messages (
    message_id  VARCHAR(255) PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Consecutivos de SKU y código de barras compartidos por equipos y productos.
CREATE TABLE code_sequences (
    code_type   VARCHAR(20) PRIMARY KEY,
    next_number BIGINT      NOT NULL DEFAULT 1,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT code_sequences_next_chk CHECK (next_number >= 1)
);

INSERT INTO code_sequences (code_type, next_number) VALUES ('sku', 1), ('barcode', 1);

-- Marcas y modelos editables (portátiles).
CREATE TABLE device_catalog_options (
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

CREATE UNIQUE INDEX device_catalog_options_unique
    ON device_catalog_options (kind, option_type, lower(name), coalesce(lower(brand), ''))
    WHERE deleted_at IS NULL;

-- ---------------------------------------------------------------------------
-- Configuración, consecutivos, stock
-- ---------------------------------------------------------------------------
CREATE TABLE settings (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT REFERENCES stores(id) ON DELETE RESTRICT,
    key             VARCHAR(80)  NOT NULL,
    value           TEXT         NOT NULL,
    description     TEXT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX settings_key_unique ON settings (COALESCE(store_id, 0), key);

CREATE TABLE invoice_sequences (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    prefix          VARCHAR(10)  NOT NULL,
    next_number     BIGINT       NOT NULL DEFAULT 1,
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT invoice_sequences_next_chk CHECK (next_number >= 1),
    CONSTRAINT invoice_sequences_store_unique UNIQUE (store_id)
);

CREATE TABLE stock_levels (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id            BIGINT  NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    catalog_product_id  BIGINT  NOT NULL REFERENCES catalog_products(id) ON DELETE RESTRICT,
    quantity            INTEGER NOT NULL DEFAULT 0,
    min_quantity        INTEGER NOT NULL DEFAULT 0,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT stock_levels_quantity_chk CHECK (quantity >= 0),
    CONSTRAINT stock_levels_min_chk CHECK (min_quantity >= 0),
    CONSTRAINT stock_levels_unique UNIQUE (store_id, catalog_product_id)
);

CREATE INDEX stock_levels_store_idx ON stock_levels (store_id);
CREATE INDEX stock_levels_product_idx ON stock_levels (catalog_product_id);

CREATE TABLE stock_movements (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    catalog_product_id BIGINT    NOT NULL REFERENCES catalog_products(id) ON DELETE RESTRICT,
    movement_type   VARCHAR(20)  NOT NULL,
    quantity        INTEGER      NOT NULL,
    unit_cost       NUMERIC(12,2),
    reason          TEXT,
    reference_type  VARCHAR(30),
    reference_id    BIGINT,
    user_id         BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT stock_movements_type_chk CHECK (movement_type IN ('entrada', 'salida', 'ajuste', 'venta', 'compra', 'prestamo', 'devolucion')),
    CONSTRAINT stock_movements_qty_chk CHECK (quantity <> 0),
    CONSTRAINT stock_movements_cost_chk CHECK (unit_cost IS NULL OR unit_cost >= 0)
);

CREATE INDEX stock_movements_store_idx ON stock_movements (store_id, created_at DESC);
CREATE INDEX stock_movements_product_idx ON stock_movements (catalog_product_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- Compras (usados y mercancía)
-- ---------------------------------------------------------------------------
CREATE TABLE purchases (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    purchase_type   VARCHAR(20)  NOT NULL,
    person_id       BIGINT REFERENCES people(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    total           NUMERIC(12,2) NOT NULL DEFAULT 0,
    payment_method  VARCHAR(20)  NOT NULL DEFAULT 'efectivo',
    notes           TEXT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT purchases_type_chk CHECK (purchase_type IN ('usado', 'mercancia')),
    CONSTRAINT purchases_payment_chk CHECK (payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto', 'retoma')),
    CONSTRAINT purchases_total_chk CHECK (total >= 0),
    CONSTRAINT purchases_used_person_chk CHECK (purchase_type <> 'usado' OR person_id IS NOT NULL)
);

CREATE INDEX purchases_store_idx ON purchases (store_id, created_at DESC);
CREATE INDEX purchases_person_idx ON purchases (person_id);

CREATE TABLE purchase_items (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purchase_id         BIGINT       NOT NULL REFERENCES purchases(id) ON DELETE RESTRICT,
    device_id           BIGINT REFERENCES devices(id) ON DELETE RESTRICT,
    catalog_product_id  BIGINT REFERENCES catalog_products(id) ON DELETE RESTRICT,
    description         VARCHAR(200) NOT NULL,
    quantity            INTEGER      NOT NULL DEFAULT 1,
    unit_cost           NUMERIC(12,2) NOT NULL DEFAULT 0,
    subtotal            NUMERIC(12,2) NOT NULL DEFAULT 0,
    CONSTRAINT purchase_items_one_target_chk CHECK (
        (device_id IS NOT NULL AND catalog_product_id IS NULL)
        OR (device_id IS NULL AND catalog_product_id IS NOT NULL)
    ),
    CONSTRAINT purchase_items_qty_chk CHECK (quantity > 0),
    CONSTRAINT purchase_items_money_chk CHECK (unit_cost >= 0 AND subtotal >= 0)
);

CREATE INDEX purchase_items_purchase_idx ON purchase_items (purchase_id);
CREATE INDEX purchase_items_device_idx ON purchase_items (device_id) WHERE device_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Ventas
-- ---------------------------------------------------------------------------
CREATE TABLE sales (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id            BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id             BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    person_id           BIGINT REFERENCES people(id) ON DELETE RESTRICT,
    receipt_number      VARCHAR(30)  NOT NULL,
    sequence_number     BIGINT       NOT NULL,
    subtotal            NUMERIC(12,2) NOT NULL DEFAULT 0,
    discount            NUMERIC(12,2) NOT NULL DEFAULT 0,
    total               NUMERIC(12,2) NOT NULL DEFAULT 0,
    payment_method      VARCHAR(20)  NOT NULL,
    payment_breakdown   JSONB        NOT NULL DEFAULT '{}'::jsonb,
    talonario_number    VARCHAR(30),
    gift_total          NUMERIC(12,2) NOT NULL DEFAULT 0,
    debt_pending_total  NUMERIC(12,2) NOT NULL DEFAULT 0,
    trade_in_total      NUMERIC(12,2) NOT NULL DEFAULT 0,
    trade_in_purchase_id BIGINT REFERENCES purchases(id) ON DELETE SET NULL,
    layaway_id          BIGINT,
    deposit_total       NUMERIC(12,2) NOT NULL DEFAULT 0,
    status              VARCHAR(20)  NOT NULL DEFAULT 'completada',
    cancellation_reason TEXT,
    cancelled_by        BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    cancelled_at        TIMESTAMPTZ,
    notes               TEXT,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ,
    CONSTRAINT sales_payment_chk CHECK (payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')),
    CONSTRAINT sales_status_chk CHECK (status IN ('completada', 'anulada')),
    CONSTRAINT sales_money_chk CHECK (subtotal >= 0 AND discount >= 0 AND total >= 0),
    CONSTRAINT sales_gift_chk CHECK (gift_total >= 0 AND debt_pending_total >= 0),
    CONSTRAINT sales_deposit_chk CHECK (deposit_total >= 0),
    CONSTRAINT sales_total_chk CHECK (total = subtotal - discount),
    CONSTRAINT sales_receipt_unique UNIQUE (store_id, receipt_number),
    CONSTRAINT sales_cancelled_chk CHECK (
        status = 'completada'
        OR (status = 'anulada' AND cancellation_reason IS NOT NULL AND cancelled_by IS NOT NULL AND cancelled_at IS NOT NULL)
    )
);

CREATE INDEX sales_store_created_idx ON sales (store_id, created_at DESC);
CREATE INDEX sales_created_idx ON sales (created_at DESC);
CREATE INDEX sales_user_idx ON sales (user_id, created_at DESC);
CREATE INDEX sales_talonario_idx ON sales (store_id, talonario_number)
    WHERE talonario_number IS NOT NULL AND deleted_at IS NULL;

CREATE TABLE sale_items (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sale_id             BIGINT       NOT NULL REFERENCES sales(id) ON DELETE RESTRICT,
    device_id           BIGINT REFERENCES devices(id) ON DELETE RESTRICT,
    catalog_product_id  BIGINT REFERENCES catalog_products(id) ON DELETE RESTRICT,
    description         VARCHAR(200) NOT NULL,
    quantity            INTEGER      NOT NULL DEFAULT 1,
    unit_price          NUMERIC(12,2) NOT NULL DEFAULT 0,
    discount            NUMERIC(12,2) NOT NULL DEFAULT 0,
    line_total          NUMERIC(12,2) NOT NULL DEFAULT 0,
    is_gift             BOOLEAN      NOT NULL DEFAULT FALSE,
    gift_value          NUMERIC(12,2) NOT NULL DEFAULT 0,
    gift_deduction      NUMERIC(12,2) NOT NULL DEFAULT 0,
    debt_pending        BOOLEAN      NOT NULL DEFAULT FALSE,
    CONSTRAINT sale_items_one_target_chk CHECK (
        (device_id IS NOT NULL AND catalog_product_id IS NULL)
        OR (device_id IS NULL AND catalog_product_id IS NOT NULL)
    ),
    CONSTRAINT sale_items_qty_chk CHECK (quantity > 0),
    CONSTRAINT sale_items_money_chk CHECK (unit_price >= 0 AND discount >= 0 AND line_total >= 0),
    CONSTRAINT sale_items_gift_chk CHECK (gift_value >= 0),
    CONSTRAINT sale_items_gift_deduction_chk CHECK (gift_deduction >= 0),
    CONSTRAINT sale_items_gift_target_chk CHECK (is_gift = FALSE OR catalog_product_id IS NOT NULL)
);

CREATE INDEX sale_items_sale_idx ON sale_items (sale_id);
CREATE INDEX sale_items_device_idx ON sale_items (device_id) WHERE device_id IS NOT NULL;
CREATE INDEX sale_items_gift_idx ON sale_items (sale_id) WHERE is_gift;
CREATE INDEX sale_items_debt_pending_idx ON sale_items (sale_id) WHERE debt_pending;

-- ---------------------------------------------------------------------------
-- Técnicos, reparaciones y mantenimientos
-- ---------------------------------------------------------------------------
CREATE TABLE technicians (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    name            VARCHAR(150) NOT NULL,
    phone           VARCHAR(30),
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT technicians_name_chk CHECK (btrim(name) <> '')
);

CREATE INDEX technicians_store_idx ON technicians (store_id) WHERE deleted_at IS NULL;

CREATE TABLE repair_types (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name            VARCHAR(150) NOT NULL,
    default_hours   NUMERIC(5,2) NOT NULL DEFAULT 24,
    description     TEXT,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT repair_types_hours_chk CHECK (default_hours > 0),
    CONSTRAINT repair_types_name_chk CHECK (btrim(name) <> '')
);

CREATE UNIQUE INDEX repair_types_name_unique ON repair_types (lower(name)) WHERE deleted_at IS NULL;

ALTER TABLE devices
    ADD CONSTRAINT devices_repair_type_fk
    FOREIGN KEY (repair_type_id) REFERENCES repair_types(id) ON DELETE SET NULL;

CREATE INDEX devices_repair_type_idx ON devices (repair_type_id) WHERE repair_type_id IS NOT NULL;

CREATE TABLE maintenance_orders (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id       BIGINT REFERENCES devices(id) ON DELETE RESTRICT,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    technician_id   BIGINT       NOT NULL REFERENCES technicians(id) ON DELETE RESTRICT,
    repair_type_id  BIGINT       NOT NULL REFERENCES repair_types(id) ON DELETE RESTRICT,
    comment         TEXT,
    estimated_hours NUMERIC(6,2) NOT NULL,
    sent_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    due_at          TIMESTAMPTZ  NOT NULL,
    returned_at     TIMESTAMPTZ,
    cost            NUMERIC(12,2) NOT NULL DEFAULT 0,
    notes           TEXT,
    status          VARCHAR(20)  NOT NULL DEFAULT 'en_servicio',
    contacted_at    TIMESTAMPTZ,
    contact_note    TEXT,
    postponed_until TIMESTAMPTZ,
    is_external     BOOLEAN      NOT NULL DEFAULT FALSE,
    customer_name   VARCHAR(150),
    customer_phone  VARCHAR(30),
    customer_document VARCHAR(30),
    external_brand  VARCHAR(80),
    external_model  VARCHAR(120),
    external_color  VARCHAR(60),
    external_serial VARCHAR(120),
    serial_kind     VARCHAR(20)  NOT NULL DEFAULT 'imei',
    customer_charge NUMERIC(12,2) NOT NULL DEFAULT 0,
    payment_method  VARCHAR(20),
    cash_movement_id BIGINT,
    cost_source     VARCHAR(10),
    cost_movement_id BIGINT,
    warranty_intake BOOLEAN      NOT NULL DEFAULT FALSE,
    added_to_inventory BOOLEAN   NOT NULL DEFAULT FALSE,
    created_by      BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT maintenance_status_chk CHECK (status IN ('en_servicio', 'devuelto', 'cancelado')),
    CONSTRAINT maintenance_hours_chk CHECK (estimated_hours > 0),
    CONSTRAINT maintenance_cost_chk CHECK (cost >= 0),
    CONSTRAINT maintenance_cost_source_chk CHECK (cost_source IS NULL OR cost_source IN ('plante', 'caja')),
    CONSTRAINT maintenance_customer_charge_chk CHECK (customer_charge >= 0),
    CONSTRAINT maintenance_serial_kind_chk CHECK (serial_kind IN ('imei', 'serial', 'codigo')),
    CONSTRAINT maintenance_payment_chk CHECK (
        payment_method IS NULL OR payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')
    ),
    CONSTRAINT maintenance_due_chk CHECK (due_at > sent_at),
    CONSTRAINT maintenance_target_chk CHECK (
        device_id IS NOT NULL
        OR (
            is_external
            AND customer_name IS NOT NULL AND btrim(customer_name) <> ''
            AND external_brand IS NOT NULL AND btrim(external_brand) <> ''
            AND external_model IS NOT NULL AND btrim(external_model) <> ''
            AND external_serial IS NOT NULL AND btrim(external_serial) <> ''
        )
    )
);

CREATE INDEX maintenance_status_due_idx ON maintenance_orders (status, due_at);
CREATE INDEX maintenance_store_idx ON maintenance_orders (store_id, status);
CREATE INDEX maintenance_external_idx ON maintenance_orders (store_id, is_external, status);

-- ---------------------------------------------------------------------------
-- Préstamos
-- ---------------------------------------------------------------------------
CREATE TABLE loans (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_type               VARCHAR(20)  NOT NULL,
    origin_store_id         BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    destination_store_id    BIGINT REFERENCES stores(id) ON DELETE RESTRICT,
    person_id               BIGINT REFERENCES people(id) ON DELETE RESTRICT,
    status                  VARCHAR(25)  NOT NULL DEFAULT 'pendiente_recepcion',
    loan_date               TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    due_date                TIMESTAMPTZ,
    term_days               INTEGER,
    total                   NUMERIC(12,2) NOT NULL DEFAULT 0,
    paid_at                 TIMESTAMPTZ,
    payment_method          VARCHAR(20),
    payment_breakdown       JSONB        NOT NULL DEFAULT '{}'::jsonb,
    sale_id                 BIGINT REFERENCES sales(id) ON DELETE RESTRICT,
    confirmed_by            BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    confirmed_at            TIMESTAMPTZ,
    returned_at             TIMESTAMPTZ,
    requested_by            BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    notes                   TEXT,
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT loans_type_chk CHECK (loan_type IN ('entre_tiendas', 'persona')),
    CONSTRAINT loans_status_chk CHECK (status IN ('pendiente_recepcion', 'abierto', 'pagado', 'devuelto', 'vendido', 'cancelado')),
    CONSTRAINT loans_term_chk CHECK (term_days IS NULL OR term_days > 0),
    CONSTRAINT loans_total_chk CHECK (total >= 0),
    CONSTRAINT loans_payment_chk CHECK (
        payment_method IS NULL
        OR payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')
    ),
    CONSTRAINT loans_paid_chk CHECK (
        status <> 'pagado'
        OR (paid_at IS NOT NULL AND sale_id IS NOT NULL AND payment_method IS NOT NULL)
    ),
    CONSTRAINT loans_target_chk CHECK (
        (loan_type = 'entre_tiendas' AND destination_store_id IS NOT NULL
         AND destination_store_id <> origin_store_id AND person_id IS NULL)
        OR (loan_type = 'persona' AND person_id IS NOT NULL AND destination_store_id IS NULL)
    ),
    CONSTRAINT loans_returned_chk CHECK (status <> 'devuelto' OR returned_at IS NOT NULL)
);

CREATE INDEX loans_status_date_idx ON loans (status, loan_date);
CREATE INDEX loans_origin_idx ON loans (origin_store_id, status);
CREATE INDEX loans_destination_idx ON loans (destination_store_id, status);
CREATE INDEX loans_due_idx ON loans (due_date) WHERE status IN ('abierto', 'pendiente_recepcion');
CREATE INDEX loans_sale_idx ON loans (sale_id) WHERE sale_id IS NOT NULL;

CREATE TABLE loan_items (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id             BIGINT       NOT NULL REFERENCES loans(id) ON DELETE RESTRICT,
    device_id           BIGINT REFERENCES devices(id) ON DELETE RESTRICT,
    catalog_product_id  BIGINT REFERENCES catalog_products(id) ON DELETE RESTRICT,
    quantity            INTEGER      NOT NULL DEFAULT 1,
    unit_price          NUMERIC(12,2) NOT NULL DEFAULT 0,
    unit_cost           NUMERIC(12,2) NOT NULL DEFAULT 0,
    settlement_status   VARCHAR(20)  NOT NULL DEFAULT 'no_aplica',
    sale_id             BIGINT REFERENCES sales(id) ON DELETE RESTRICT,
    notes               TEXT,
    CONSTRAINT loan_items_one_target_chk CHECK (
        (device_id IS NOT NULL AND catalog_product_id IS NULL)
        OR (device_id IS NULL AND catalog_product_id IS NOT NULL)
    ),
    CONSTRAINT loan_items_qty_chk CHECK (
        (device_id IS NOT NULL AND quantity = 1)
        OR (catalog_product_id IS NOT NULL AND quantity > 0)
    ),
    CONSTRAINT loan_items_settlement_chk CHECK (settlement_status IN ('no_aplica', 'pendiente', 'liquidado')),
    CONSTRAINT loan_items_price_chk CHECK (unit_price >= 0 AND unit_cost >= 0),
    CONSTRAINT loan_items_sale_chk CHECK ((settlement_status = 'liquidado') = (sale_id IS NOT NULL))
);

CREATE INDEX loan_items_loan_idx ON loan_items (loan_id);
CREATE INDEX loan_items_device_idx ON loan_items (device_id) WHERE device_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Trazabilidad (se crea al final porque referencia casi todo)
-- ---------------------------------------------------------------------------
CREATE TABLE device_events (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id           BIGINT       NOT NULL REFERENCES devices(id) ON DELETE RESTRICT,
    store_id            BIGINT REFERENCES stores(id) ON DELETE RESTRICT,
    user_id             BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    person_id           BIGINT REFERENCES people(id) ON DELETE RESTRICT,
    event_type          VARCHAR(30)  NOT NULL,
    description         TEXT         NOT NULL,
    purchase_id         BIGINT REFERENCES purchases(id) ON DELETE RESTRICT,
    sale_id             BIGINT REFERENCES sales(id) ON DELETE RESTRICT,
    maintenance_order_id BIGINT REFERENCES maintenance_orders(id) ON DELETE RESTRICT,
    loan_id             BIGINT REFERENCES loans(id) ON DELETE RESTRICT,
    metadata            JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT device_events_type_chk CHECK (event_type IN (
        'ingreso', 'compra', 'etiqueta', 'servicio', 'retorno', 'contacto',
        'prestamo', 'recepcion', 'devolucion', 'venta', 'anulacion',
        'ajuste', 'cambio_estado', 'reingreso', 'garantia', 'otro'
    ))
);

CREATE INDEX device_events_device_idx ON device_events (device_id, created_at DESC);
CREATE INDEX device_events_created_idx ON device_events (created_at DESC);
CREATE INDEX device_events_person_idx ON device_events (person_id);

-- ---------------------------------------------------------------------------
-- Caja
-- ---------------------------------------------------------------------------
CREATE TABLE cash_openings (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    business_date   DATE         NOT NULL,
    opening_amount  NUMERIC(12,2) NOT NULL DEFAULT 0,
    notes           TEXT,
    opened_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT cash_openings_amount_chk CHECK (opening_amount >= 0),
    CONSTRAINT cash_openings_unique UNIQUE (store_id, business_date)
);

CREATE TABLE cash_closings (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id            BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id             BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    business_date       DATE         NOT NULL,
    opening_amount      NUMERIC(12,2) NOT NULL DEFAULT 0,
    sales_cash          NUMERIC(12,2) NOT NULL DEFAULT 0,
    sales_transfer      NUMERIC(12,2) NOT NULL DEFAULT 0,
    sales_card          NUMERIC(12,2) NOT NULL DEFAULT 0,
    sales_mixed         NUMERIC(12,2) NOT NULL DEFAULT 0,
    sales_total         NUMERIC(12,2) NOT NULL DEFAULT 0,
    other_income        NUMERIC(12,2) NOT NULL DEFAULT 0,
    expenses            NUMERIC(12,2) NOT NULL DEFAULT 0,
    expected_cash       NUMERIC(12,2) NOT NULL DEFAULT 0,
    counted_cash        NUMERIC(12,2) NOT NULL DEFAULT 0,
    difference          NUMERIC(12,2) GENERATED ALWAYS AS (counted_cash - expected_cash) STORED,
    notes               TEXT,
    status              VARCHAR(20)  NOT NULL DEFAULT 'cerrada',
    reopened_by         BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    reopened_at         TIMESTAMPTZ,
    reopen_reason       TEXT,
    closed_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT cash_closings_status_chk CHECK (status IN ('cerrada', 'reabierta')),
    CONSTRAINT cash_closings_money_chk CHECK (
        opening_amount >= 0 AND sales_cash >= 0 AND sales_transfer >= 0
        AND sales_card >= 0 AND sales_mixed >= 0 AND sales_total >= 0
        AND other_income >= 0 AND expenses >= 0 AND expected_cash >= 0 AND counted_cash >= 0
    ),
    CONSTRAINT cash_closings_unique UNIQUE (store_id, business_date),
    CONSTRAINT cash_closings_reopen_chk CHECK (
        status = 'cerrada'
        OR (status = 'reabierta' AND reopened_by IS NOT NULL AND reopened_at IS NOT NULL AND reopen_reason IS NOT NULL)
    )
);

CREATE INDEX cash_closings_store_date_idx ON cash_closings (store_id, business_date DESC);

CREATE TABLE cash_movements (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    business_date   DATE         NOT NULL,
    movement_type   VARCHAR(20)  NOT NULL,
    concept         VARCHAR(200) NOT NULL,
    amount          NUMERIC(12,2) NOT NULL,
    payment_method  VARCHAR(20)  NOT NULL DEFAULT 'efectivo',
    reference_type  VARCHAR(30),
    reference_id    BIGINT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT cash_movements_type_chk CHECK (movement_type IN ('apertura', 'ingreso', 'egreso', 'ajuste')),
    CONSTRAINT cash_movements_payment_chk CHECK (payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto')),
    CONSTRAINT cash_movements_amount_chk CHECK (amount >= 0),
    CONSTRAINT cash_movements_concept_chk CHECK (btrim(concept) <> '')
);

CREATE INDEX cash_movements_store_date_idx ON cash_movements (store_id, business_date);

ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_cash_movement_fk
    FOREIGN KEY (cash_movement_id) REFERENCES cash_movements(id) ON DELETE RESTRICT;

ALTER TABLE maintenance_orders
    ADD CONSTRAINT maintenance_cost_movement_fk
    FOREIGN KEY (cost_movement_id) REFERENCES cash_movements(id) ON DELETE RESTRICT;

-- ---------------------------------------------------------------------------
-- Deudas por objeto de inventario y abonos individuales
-- ---------------------------------------------------------------------------
CREATE TABLE debts (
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

CREATE INDEX debts_store_created_idx ON debts (store_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX debts_balance_idx ON debts (store_id, balance) WHERE deleted_at IS NULL;
CREATE INDEX debts_device_idx ON debts (device_id) WHERE device_id IS NOT NULL;
CREATE INDEX debts_product_idx ON debts (catalog_product_id) WHERE catalog_product_id IS NOT NULL;
CREATE INDEX debts_person_idx ON debts (creditor_person_id) WHERE creditor_person_id IS NOT NULL;
CREATE INDEX debts_purchase_idx ON debts (purchase_id) WHERE purchase_id IS NOT NULL;

CREATE TABLE debt_payments (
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

CREATE INDEX debt_payments_debt_idx ON debt_payments (debt_id, created_at DESC);
CREATE INDEX debt_payments_store_idx ON debt_payments (store_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- Plante: capital de trabajo que el administrador fija por tienda
-- ---------------------------------------------------------------------------
CREATE TABLE store_capital (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT        NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    capital_type    VARCHAR(20)   NOT NULL DEFAULT 'equipos',
    base_amount     NUMERIC(12,2) NOT NULL,
    fixed_by        BIGINT        REFERENCES users(id) ON DELETE RESTRICT,
    fixed_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    notes           TEXT,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT store_capital_amount_chk CHECK (base_amount >= 0),
    CONSTRAINT store_capital_type_chk CHECK (capital_type IN ('equipos', 'accesorios'))
);

CREATE UNIQUE INDEX store_capital_store_type_unique
    ON store_capital (store_id, capital_type) WHERE deleted_at IS NULL;
CREATE INDEX store_capital_fixed_at_idx ON store_capital (fixed_at DESC);

-- Movimientos manuales de capital: el administrador suma el sobrante de caja.
CREATE TABLE capital_movements (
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

CREATE INDEX capital_movements_store_idx
    ON capital_movements (store_id, capital_type, created_at DESC);

-- Gastos y deudas del negocio. Descuentan del plante si affects_plante está activo.
CREATE TABLE personal_expenses (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    description     VARCHAR(200) NOT NULL,
    observation     TEXT,
    amount          NUMERIC(12,2) NOT NULL,
    expense_date    DATE         NOT NULL DEFAULT CURRENT_DATE,
    affects_plante  BOOLEAN      NOT NULL DEFAULT FALSE,
    capital_type    VARCHAR(20)  NOT NULL DEFAULT 'equipos',
    cash_movement_id BIGINT REFERENCES cash_movements(id) ON DELETE RESTRICT,
    expense_type    VARCHAR(20)  NOT NULL DEFAULT 'gasto',
    creditor_name   VARCHAR(150),
    paid_amount     NUMERIC(12,2) NOT NULL DEFAULT 0,
    due_date        DATE,
    status          VARCHAR(20)  NOT NULL DEFAULT 'pendiente',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT personal_expenses_amount_chk CHECK (amount > 0),
    CONSTRAINT personal_expenses_capital_chk CHECK (capital_type IN ('equipos', 'accesorios')),
    CONSTRAINT personal_expenses_description_chk CHECK (btrim(description) <> '')
);

CREATE INDEX personal_expenses_store_idx
    ON personal_expenses (store_id, expense_date DESC) WHERE deleted_at IS NULL;

-- Abonos a las deudas del negocio
CREATE TABLE personal_expense_payments (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    expense_id      BIGINT       NOT NULL REFERENCES personal_expenses(id) ON DELETE CASCADE,
    store_id        BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    amount          NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    payment_method  VARCHAR(20)  NOT NULL DEFAULT 'efectivo',
    payment_date    DATE         NOT NULL DEFAULT CURRENT_DATE,
    notes           TEXT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX personal_expense_payments_expense_idx
    ON personal_expense_payments (expense_id);
CREATE INDEX personal_expense_payments_store_idx
    ON personal_expense_payments (store_id, payment_date DESC);

-- Cierre diario de las deudas de equipos vendidos.
CREATE TABLE debt_closings (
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

CREATE INDEX debt_closings_store_idx ON debt_closings (store_id, business_date DESC);

-- ---------------------------------------------------------------------------
-- Garantías: reclamos sobre equipos vendidos y cambios por equipo de inventario
-- ---------------------------------------------------------------------------
CREATE TABLE warranty_claims (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id                BIGINT       NOT NULL REFERENCES stores(id) ON DELETE RESTRICT,
    claim_number            VARCHAR(30)  NOT NULL,
    sale_id                 BIGINT       REFERENCES sales(id) ON DELETE RESTRICT,
    sale_item_id            BIGINT       REFERENCES sale_items(id) ON DELETE RESTRICT,
    device_id               BIGINT       NOT NULL REFERENCES devices(id) ON DELETE RESTRICT,
    person_id               BIGINT       REFERENCES people(id) ON DELETE RESTRICT,
    customer_name           VARCHAR(150) NOT NULL,
    reported_fault          VARCHAR(300) NOT NULL,
    repair_type_id          BIGINT       REFERENCES repair_types(id) ON DELETE SET NULL,
    is_pre_system           BOOLEAN      NOT NULL DEFAULT FALSE,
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
    charge_amount           NUMERIC(12,2) NOT NULL DEFAULT 0,
    charge_reason           VARCHAR(300),
    charge_payment_method   VARCHAR(20),
    charge_payment_breakdown JSONB       NOT NULL DEFAULT '{}'::jsonb,
    charged_at              TIMESTAMPTZ,
    charged_by              BIGINT       REFERENCES users(id) ON DELETE RESTRICT,
    responsible             VARCHAR(12),
    local_cost              NUMERIC(12,2) NOT NULL DEFAULT 0,
    local_cost_source       VARCHAR(10),
    local_cost_at           TIMESTAMPTZ,
    local_cost_by           BIGINT       REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT warranty_claims_responsible_chk CHECK (
        responsible IS NULL OR responsible IN ('local', 'cliente', 'compartido')
    ),
    CONSTRAINT warranty_claims_local_cost_chk CHECK (
        local_cost = 0
        OR (local_cost > 0 AND local_cost_at IS NOT NULL
            AND local_cost_source IS NOT NULL AND local_cost_source IN ('plante', 'caja'))
    ),
    CONSTRAINT warranty_claims_number_unique UNIQUE (store_id, claim_number),
    CONSTRAINT warranty_claims_charge_chk CHECK (
        charge_amount = 0
        OR (charge_amount > 0 AND charge_reason IS NOT NULL
            AND charge_payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto'))
    ),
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

CREATE INDEX warranty_claims_store_created_idx
    ON warranty_claims (store_id, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX warranty_claims_status_idx
    ON warranty_claims (store_id, status) WHERE deleted_at IS NULL;
CREATE INDEX warranty_claims_device_idx
    ON warranty_claims (device_id) WHERE deleted_at IS NULL;
CREATE INDEX warranty_claims_sale_idx
    ON warranty_claims (sale_id);
CREATE UNIQUE INDEX warranty_claims_open_device_unique
    ON warranty_claims (device_id)
    WHERE status IN ('recibida', 'en_reparacion', 'lista') AND deleted_at IS NULL;

-- ---------------------------------------------------------------------------
-- Apartados
-- ---------------------------------------------------------------------------
CREATE TABLE layaways (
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

CREATE UNIQUE INDEX layaways_active_device_unique
    ON layaways (device_id) WHERE status = 'activo';
CREATE INDEX layaways_store_idx ON layaways (store_id, status, created_at DESC);
CREATE INDEX layaways_expires_idx ON layaways (expires_at) WHERE status = 'activo';

ALTER TABLE sales
    ADD CONSTRAINT sales_layaway_fk
    FOREIGN KEY (layaway_id) REFERENCES layaways(id) ON DELETE RESTRICT;
CREATE INDEX sales_layaway_idx ON sales (layaway_id) WHERE layaway_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Alertas y auditoría
-- ---------------------------------------------------------------------------
CREATE TABLE alerts_state (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    alert_type      VARCHAR(30)  NOT NULL,
    alert_key       VARCHAR(100) NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'pendiente',
    note            TEXT,
    postponed_until TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT alerts_state_type_chk CHECK (alert_type IN ('mantenimiento', 'prestamo')),
    CONSTRAINT alerts_state_status_chk CHECK (status IN ('pendiente', 'contactado', 'pospuesto', 'resuelto')),
    CONSTRAINT alerts_state_unique UNIQUE (user_id, alert_type, alert_key)
);

CREATE INDEX alerts_state_user_idx ON alerts_state (user_id, status);

-- ---------------------------------------------------------------------------
-- Dispositivos preferidos por usuario (impresoras y escáner)
-- ---------------------------------------------------------------------------
CREATE TABLE user_devices (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    device_type       VARCHAR(20)  NOT NULL,
    display_name      VARCHAR(120) NOT NULL,
    connection_type   VARCHAR(20)  NOT NULL,
    device_key        VARCHAR(200) NOT NULL,
    vendor_id         INTEGER,
    product_id        INTEGER,
    serial_number     VARCHAR(120),
    metadata          JSONB        NOT NULL DEFAULT '{}'::jsonb,
    last_connected_at TIMESTAMPTZ,
    last_tested_at    TIMESTAMPTZ,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT user_devices_type_chk CHECK (device_type IN ('thermal_printer', 'label_printer', 'scanner')),
    CONSTRAINT user_devices_connection_chk CHECK (connection_type IN ('usb', 'serial', 'bluetooth', 'system', 'keyboard', 'hid', 'manual')),
    CONSTRAINT user_devices_name_chk CHECK (btrim(display_name) <> ''),
    CONSTRAINT user_devices_key_chk CHECK (btrim(device_key) <> ''),
    CONSTRAINT user_devices_vendor_chk CHECK (vendor_id IS NULL OR vendor_id BETWEEN 0 AND 65535),
    CONSTRAINT user_devices_product_chk CHECK (product_id IS NULL OR product_id BETWEEN 0 AND 65535),
    CONSTRAINT user_devices_unique UNIQUE (user_id, device_type)
);

CREATE INDEX user_devices_user_idx ON user_devices (user_id, device_type);

CREATE TABLE audit_log (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    store_id        BIGINT REFERENCES stores(id) ON DELETE RESTRICT,
    action          VARCHAR(60)  NOT NULL,
    entity_type     VARCHAR(50)  NOT NULL,
    entity_id       BIGINT,
    details         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    ip_address      VARCHAR(45),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT audit_action_chk CHECK (btrim(action) <> '')
);

CREATE INDEX audit_log_created_idx ON audit_log (created_at DESC);
CREATE INDEX audit_log_entity_idx ON audit_log (entity_type, entity_id);

-- ---------------------------------------------------------------------------
-- Trigger updated_at
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_stores_updated_at BEFORE UPDATE ON stores FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_people_updated_at BEFORE UPDATE ON people FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_categories_updated_at BEFORE UPDATE ON categories FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_catalog_products_updated_at BEFORE UPDATE ON catalog_products FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_devices_updated_at BEFORE UPDATE ON devices FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_layaways_updated_at BEFORE UPDATE ON layaways FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_settings_updated_at BEFORE UPDATE ON settings FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_invoice_sequences_updated_at BEFORE UPDATE ON invoice_sequences FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_stock_levels_updated_at BEFORE UPDATE ON stock_levels FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_purchases_updated_at BEFORE UPDATE ON purchases FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_sales_updated_at BEFORE UPDATE ON sales FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_technicians_updated_at BEFORE UPDATE ON technicians FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_repair_types_updated_at BEFORE UPDATE ON repair_types FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_maintenance_updated_at BEFORE UPDATE ON maintenance_orders FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_loans_updated_at BEFORE UPDATE ON loans FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_cash_closings_updated_at BEFORE UPDATE ON cash_closings FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_debts_updated_at BEFORE UPDATE ON debts FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_store_capital_updated_at BEFORE UPDATE ON store_capital FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_device_catalog_options_updated_at BEFORE UPDATE ON device_catalog_options FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_personal_expenses_updated_at BEFORE UPDATE ON personal_expenses FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_debt_closings_updated_at BEFORE UPDATE ON debt_closings FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_warranty_claims_updated_at BEFORE UPDATE ON warranty_claims FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_alerts_state_updated_at BEFORE UPDATE ON alerts_state FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_user_devices_updated_at BEFORE UPDATE ON user_devices FOR EACH ROW EXECUTE FUNCTION set_updated_at();

COMMIT;
