-- ---------------------------------------------------------------------------
-- Color del equipo recibido desde afuera (punto 1).
-- Los mantenimientos externos se registran con datos mínimos: marca, modelo,
-- color, IMEI/serial y los datos del cliente. Falta el color, que se guarda
-- también en el dispositivo cuando el equipo entra al inventario por garantía.
-- Migración idempotente para PostgreSQL 16.
-- ---------------------------------------------------------------------------

ALTER TABLE maintenance_orders
    ADD COLUMN IF NOT EXISTS external_color VARCHAR(60);

COMMENT ON COLUMN maintenance_orders.external_color IS
    'Color del equipo externo recibido en servicio (dato mínimo del cliente).';
