-- ============================================================================
-- MONSTER - Migración 20261105: Banderas de Proveedor y Cliente en People
-- Diferencia estrictamente los clientes del POS de los proveedores de mercancía
-- ============================================================================

ALTER TABLE people ADD COLUMN IF NOT EXISTS is_supplier BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE people ADD COLUMN IF NOT EXISTS is_customer BOOLEAN NOT NULL DEFAULT true;

-- Índices parciales para consultas ultra-rápidas en listados filtrados
CREATE INDEX IF NOT EXISTS people_is_supplier_idx ON people (is_supplier) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS people_is_customer_idx ON people (is_customer) WHERE deleted_at IS NULL;

-- Si existen personas que ya tenían deudas asociadas como acreedor, se marcan como proveedores
UPDATE people
SET is_supplier = true
WHERE id IN (
    SELECT DISTINCT creditor_person_id 
    FROM debts 
    WHERE creditor_person_id IS NOT NULL
);
