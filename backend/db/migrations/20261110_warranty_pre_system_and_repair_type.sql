-- 20261110_warranty_pre_system_and_repair_type.sql
-- Permite registrar reclamos de garantía para equipos vendidos antes del sistema
-- (sale_id nullable), añade repair_type_id para asociar el tipo de reparación requerida
-- y agrega la bandera is_pre_system.

BEGIN;

-- 1. Permitir que sale_id sea NULL en warranty_claims
ALTER TABLE warranty_claims ALTER COLUMN sale_id DROP NOT NULL;

-- 2. Agregar repair_type_id referenciando repair_types(id)
ALTER TABLE warranty_claims ADD COLUMN IF NOT EXISTS repair_type_id BIGINT REFERENCES repair_types(id) ON DELETE SET NULL;

-- 3. Agregar bandera is_pre_system
ALTER TABLE warranty_claims ADD COLUMN IF NOT EXISTS is_pre_system BOOLEAN NOT NULL DEFAULT FALSE;

-- 4. Índices para acelerar consultas
CREATE INDEX IF NOT EXISTS idx_warranty_claims_repair_type ON warranty_claims(repair_type_id);
CREATE INDEX IF NOT EXISTS idx_warranty_claims_pre_system ON warranty_claims(is_pre_system) WHERE is_pre_system IS TRUE;

COMMIT;
