-- Migración: Soporte de retoma / equipo usado como parte de pago en el módulo de ventas
-- Permite registrar el valor de retoma y el vínculo a la compra de usado generada.

ALTER TABLE sales ADD COLUMN IF NOT EXISTS trade_in_total NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS trade_in_purchase_id BIGINT REFERENCES purchases(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_sales_trade_in_purchase_id ON sales(trade_in_purchase_id);

-- Permitir método de pago 'retoma' en compras de usados vinculadas a una venta
ALTER TABLE purchases DROP CONSTRAINT IF EXISTS purchases_payment_chk;
ALTER TABLE purchases ADD CONSTRAINT purchases_payment_chk CHECK (payment_method IN ('efectivo', 'transferencia', 'tarjeta', 'mixto', 'retoma'));
