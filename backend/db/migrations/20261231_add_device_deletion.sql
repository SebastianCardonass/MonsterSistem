-- 2026-12-31: Borrar equipos del inventario con motivo obligatorio.
-- El superadministrador escoge qué administradores pueden hacerlo. El borrado es
-- lógico: el equipo conserva su historial, el motivo y quién lo borró.
-- Migración idempotente para PostgreSQL 16.

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS can_delete_devices BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS deleted_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT,
    -- TRUE: el equipo existió y se perdió; su costo sigue descontado del plante.
    ADD COLUMN IF NOT EXISTS delete_keeps_expense BOOLEAN NOT NULL DEFAULT FALSE;
