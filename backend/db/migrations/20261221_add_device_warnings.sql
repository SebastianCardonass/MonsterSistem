-- 2026-12-21: Avisos del teléfono.
-- Al ingresar un teléfono (nuevo, usado o comprado de segunda) se marcan los
-- avisos que muestra el sistema del equipo: cámara, pantalla, batería o
-- Face ID. Se guardan como lista; un equipo sin avisos queda con la lista vacía.
-- Telegram (/buscar) los muestra junto a cada equipo.

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS warnings TEXT[] NOT NULL DEFAULT '{}';

ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_warnings_chk;

ALTER TABLE devices
    ADD CONSTRAINT devices_warnings_chk
    CHECK (warnings <@ ARRAY['camara', 'pantalla', 'bateria', 'face_id']::TEXT[]);
