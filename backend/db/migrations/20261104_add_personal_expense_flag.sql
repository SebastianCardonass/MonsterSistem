-- ---------------------------------------------------------------------------
-- Bandera por usuario para el módulo de gastos personales (punto 3).
-- Solo los usuarios habilitados pueden registrar sus propios gastos, y esos
-- gastos pueden descontarse del plante cuando se marca affects_plante.
-- Migración idempotente para PostgreSQL 16.
-- ---------------------------------------------------------------------------

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS can_personal_expenses BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN users.can_personal_expenses IS
    'Habilita el registro de gastos personales del usuario (deudas propias).';
