-- 2026-11-02: Número de talonario de la venta (libreta física de comprobantes).
-- Se exige cuando la venta incluye equipos serializados (teléfonos, tablets,
-- relojes y portátiles); queda vacío en ventas de solo productos por cantidad.

ALTER TABLE sales
    ADD COLUMN IF NOT EXISTS talonario_number VARCHAR(30);

CREATE INDEX IF NOT EXISTS sales_talonario_idx ON sales (store_id, talonario_number)
    WHERE talonario_number IS NOT NULL AND deleted_at IS NULL;
