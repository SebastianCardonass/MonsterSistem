-- Reparación pendiente en equipos usados.
-- Aplicar una sola vez sobre bases existentes (monster_db / monster_test):
--   psql -U monster_user -d monster_db -f backend/db/migrations/20261027_add_repair_pending.sql
ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS repair_pending BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS devices_repair_pending_idx
    ON devices (store_id)
    WHERE repair_pending AND deleted_at IS NULL;
