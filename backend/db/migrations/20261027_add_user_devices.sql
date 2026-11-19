-- ---------------------------------------------------------------------------
-- Preferencias de dispositivos por usuario: impresora térmica, impresora de
-- etiquetas y escáner. Migración idempotente para PostgreSQL 16.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS user_devices (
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

CREATE INDEX IF NOT EXISTS user_devices_user_idx ON user_devices (user_id, device_type);

DROP TRIGGER IF EXISTS trg_user_devices_updated_at ON user_devices;
CREATE TRIGGER trg_user_devices_updated_at
    BEFORE UPDATE ON user_devices
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
