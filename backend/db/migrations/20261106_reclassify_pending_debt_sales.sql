-- ---------------------------------------------------------------------------
-- Reclasificación de ventas históricas con deuda pendiente perdida.
--
-- Hasta la versión 20261103 la venta de un equipo cuya deuda con el proveedor
-- aún no estaba definida no guardaba sale_items.debt_pending ni
-- sales.debt_pending_total. El sistema reservaba en caja el precio completo del
-- equipo: el plante sumaba un equipo que todavía no tiene costo real, el
-- cierre de equipos con deuda nunca mostraba la venta y el cuadre no cuadraba.
--
-- Este script marca esas líneas, recalcula el total pendiente de cada venta y
-- baja el ingreso de caja al efectivo que realmente pertenece al día. La parte
-- pendiente se cierra aparte, en Cuadre Pendientes.
--
-- Idempotente para PostgreSQL 16: vuelve a correr y no duplica nada.
-- ---------------------------------------------------------------------------

UPDATE sale_items si
   SET debt_pending = TRUE
  FROM sales s, devices d
 WHERE si.sale_id = s.id
   AND si.device_id = d.id
   AND s.status = 'completada'
   AND s.deleted_at IS NULL
   AND si.debt_pending = FALSE
   AND d.debt_pending = TRUE
   AND d.deleted_at IS NULL
   AND NOT EXISTS (
         SELECT 1
           FROM debts de
          WHERE de.device_id = d.id
            AND de.deleted_at IS NULL
       );

UPDATE sales s
   SET debt_pending_total = COALESCE(
         (SELECT SUM(si.line_total)
            FROM sale_items si
           WHERE si.sale_id = s.id
             AND si.debt_pending),
         0)
 WHERE s.status = 'completada'
   AND s.deleted_at IS NULL
   AND s.debt_pending_total <> COALESCE(
         (SELECT SUM(si.line_total)
            FROM sale_items si
           WHERE si.sale_id = s.id
             AND si.debt_pending),
         0);

UPDATE cash_movements cm
   SET amount = s.total - s.debt_pending_total,
       concept = cm.concept || ' (deuda pendiente por definir)'
  FROM sales s
 WHERE cm.reference_type = 'sale'
   AND cm.reference_id = s.id
   AND cm.movement_type = 'ingreso'
   AND cm.payment_method = 'efectivo'
   AND s.payment_method = 'efectivo'
   AND s.status = 'completada'
   AND s.deleted_at IS NULL
   AND s.debt_pending_total > 0
   AND s.debt_pending_total < s.total
   AND cm.amount = s.total;
