-- 2026-12-18: Fotos obligatorias de equipos.
-- Cada equipo que entra al inventario (ingreso manual, compra de usado o
-- retoma en venta) queda marcado con photos_requested_at. Mientras no tenga
-- las fotos mínimas tomadas después de esa fecha, aparece como pendiente en
-- la sección "Fotos de equipos". Los equipos que ya existían no se marcan.
-- Los archivos viven en Cloudflare R2; aquí solo se guarda su llave y su URL.

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS photos_requested_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS devices_photos_requested_idx ON devices (store_id)
    WHERE photos_requested_at IS NOT NULL AND deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS device_photos (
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

CREATE INDEX IF NOT EXISTS device_photos_device_idx ON device_photos (device_id)
    WHERE deleted_at IS NULL;
