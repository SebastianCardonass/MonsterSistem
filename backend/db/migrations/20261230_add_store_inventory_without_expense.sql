-- 2026-12-30: Permiso por tienda para montar inventario sin registrar gasto.
-- Lo activa el superadministrador. Mientras está activo, lo que registre
-- cualquier usuario de la tienda no se descuenta del plante.

ALTER TABLE stores
    ADD COLUMN IF NOT EXISTS inventory_without_expense BOOLEAN NOT NULL DEFAULT FALSE;
