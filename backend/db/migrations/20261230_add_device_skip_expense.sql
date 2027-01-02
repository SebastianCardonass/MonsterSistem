-- 2026-12-30: Montar inventario sin registrar gasto (solo superadministrador).
-- El equipo entra al inventario con su costo real, pero ese costo no se
-- descuenta del plante de la tienda como "Dispositivos ingresados".

ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS skip_expense BOOLEAN NOT NULL DEFAULT FALSE;
