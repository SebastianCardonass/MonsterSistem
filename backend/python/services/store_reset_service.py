"""Borrado del inventario y del historial de ventas de una tienda.

Solo para el superadministrador y sin vuelta atrás: las filas se eliminan de
verdad. Los usuarios, los ajustes de la tienda, los clientes y el catálogo
nunca se tocan, y los datos de las demás tiendas tampoco.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from models import Store, User
from utils.audit import log_audit
from utils.errors import ApiError

CONFIRMATIONS = 3

_SALES = "SELECT id FROM sales WHERE store_id = :s"
_PURCHASES = "SELECT id FROM purchases WHERE store_id = :s"
_LOANS = "SELECT id FROM loans WHERE origin_store_id = :s OR destination_store_id = :s"
_DEVICES = "SELECT id FROM devices WHERE store_id = :s"
# Deudas que nacieron del inventario; las demás deudas de la tienda se conservan.
_STOCK_DEBTS = f"""
    SELECT id FROM debts WHERE store_id = :s AND (
        device_id IS NOT NULL OR catalog_product_id IS NOT NULL
        OR purchase_id IN ({_PURCHASES}))
"""
_ALL_DEBTS = "SELECT id FROM debts WHERE store_id = :s"

# Equipos de la tienda que también aparecen en documentos de otra tienda.
_SHARED_DEVICES = f"""
    SELECT d.id FROM devices d WHERE d.store_id = :s AND (
        EXISTS (SELECT 1 FROM purchase_items i JOIN purchases p ON p.id = i.purchase_id
                WHERE i.device_id = d.id AND p.store_id <> :s)
        OR EXISTS (SELECT 1 FROM sale_items i JOIN sales v ON v.id = i.sale_id
                   WHERE i.device_id = d.id AND v.store_id <> :s)
        OR EXISTS (SELECT 1 FROM warranty_claims w WHERE w.store_id <> :s
                   AND (w.device_id = d.id OR w.replacement_device_id = d.id))
        OR EXISTS (SELECT 1 FROM layaways l WHERE l.device_id = d.id AND l.store_id <> :s)
        OR EXISTS (SELECT 1 FROM maintenance_orders m WHERE m.device_id = d.id AND m.store_id <> :s)
        OR EXISTS (SELECT 1 FROM debts x WHERE x.device_id = d.id AND x.store_id <> :s)
        OR EXISTS (SELECT 1 FROM loan_items i WHERE i.device_id = d.id AND i.loan_id NOT IN ({_LOANS}))
    )
"""

_COUNTS = {
    "devices": "SELECT count(*) FROM devices WHERE store_id = :s AND deleted_at IS NULL",
    "accessory_units": "SELECT coalesce(sum(quantity), 0) FROM stock_levels WHERE store_id = :s",
    "sales": "SELECT count(*) FROM sales WHERE store_id = :s",
    "purchases": "SELECT count(*) FROM purchases WHERE store_id = :s",
    "layaways": "SELECT count(*) FROM layaways WHERE store_id = :s",
    "warranties": "SELECT count(*) FROM warranty_claims WHERE store_id = :s",
    "repairs": "SELECT count(*) FROM maintenance_orders WHERE store_id = :s AND device_id IS NOT NULL",
    "loans": f"SELECT count(*) FROM ({_LOANS}) q",
    "debts": f"SELECT count(*) FROM ({_STOCK_DEBTS}) q",
    "cash_days": "SELECT count(*) FROM cash_openings WHERE store_id = :s",
}


def _open_transfers(db: Session, store_id: int) -> int:
    return int(db.execute(text(
        "SELECT count(*) FROM loans WHERE loan_type = 'entre_tiendas' "
        "AND status IN ('pendiente_recepcion', 'abierto') "
        "AND (origin_store_id = :s OR destination_store_id = :s)"
    ), {"s": store_id}).scalar_one())


def preview(db: Session, store: Store) -> dict[str, Any]:
    """Cuánto se borraría, para mostrarlo antes de confirmar."""
    counts = {
        key: int(db.execute(text(sql), {"s": store.id}).scalar_one())
        for key, sql in _COUNTS.items()
    }
    return {
        "store": {"id": store.id, "name": store.name, "code": store.code},
        "counts": counts,
        "open_transfers": _open_transfers(db, store.id),
    }


def reset_store(
    db: Session, actor: User, store: Store, *, confirmations: Any, everything: bool = False
) -> dict[str, Any]:
    """Borra inventario y ventas. `everything` borra además caja, gastos, deudas y plante.

    `everything` no se expone en la API: solo lo usa reset_store.py en el servidor.
    """
    if actor.role != "superadministrador":
        raise ApiError("Solo el superadministrador puede borrar los datos de una tienda.", 403)
    if isinstance(confirmations, bool) or confirmations != CONFIRMATIONS:
        raise ApiError(
            "Debes aceptar las tres confirmaciones para borrar.",
            422,
            {"confirmations": "Faltan confirmaciones."},
        )

    # Bloquea la tienda: una venta o un ingreso nuevo espera a que termine el borrado.
    db.execute(text("SELECT id FROM stores WHERE id = :s FOR UPDATE"), {"s": store.id})
    summary = preview(db, store)
    if summary["open_transfers"]:
        raise ApiError(
            "Esta tienda tiene préstamos abiertos con otra tienda. "
            "Ciérralos en Préstamos antes de borrar.",
            409,
        )

    def run(sql: str) -> int:
        return db.execute(text(sql), {"s": store.id}).rowcount

    shared = [int(i) for i in db.execute(text(_SHARED_DEVICES), {"s": store.id}).scalars()]
    debts = _ALL_DEBTS if everything else _STOCK_DEBTS
    orders = "SELECT id FROM maintenance_orders WHERE store_id = :s"
    if not everything:
        orders += " AND device_id IS NOT NULL"

    # Eventos: fuera los de la tienda; en los equipos que siguen en otra, solo se sueltan.
    run(f"DELETE FROM device_events WHERE store_id = :s OR device_id IN ({_DEVICES})")
    for column, ids in (
        ("sale_id", _SALES),
        ("purchase_id", _PURCHASES),
        ("loan_id", _LOANS),
        ("maintenance_order_id", orders),
    ):
        run(f"UPDATE device_events SET {column} = NULL WHERE {column} IN ({ids})")

    # Documentos de otras tiendas que apuntan a una venta o compra que se borra.
    run(
        "UPDATE warranty_claims SET sale_id = NULL, sale_item_id = NULL "
        f"WHERE store_id <> :s AND (sale_id IN ({_SALES}) "
        f"OR sale_item_id IN (SELECT id FROM sale_items WHERE sale_id IN ({_SALES})))"
    )
    run(f"UPDATE debts SET purchase_id = NULL WHERE store_id <> :s AND purchase_id IN ({_PURCHASES})")

    run("DELETE FROM warranty_claims WHERE store_id = :s")
    run(f"DELETE FROM loan_items WHERE loan_id IN ({_LOANS})")
    run("DELETE FROM loans WHERE origin_store_id = :s OR destination_store_id = :s")
    run("UPDATE sales SET layaway_id = NULL WHERE store_id = :s")
    run("DELETE FROM layaways WHERE store_id = :s")
    run(f"DELETE FROM sale_items WHERE sale_id IN ({_SALES})")
    run("DELETE FROM sales WHERE store_id = :s")
    run(f"DELETE FROM debt_payments WHERE debt_id IN ({debts})")
    run(f"DELETE FROM debts WHERE id IN ({debts})")
    run(f"DELETE FROM maintenance_orders WHERE id IN ({orders})")
    run(f"DELETE FROM purchase_items WHERE purchase_id IN ({_PURCHASES})")
    run("DELETE FROM purchases WHERE store_id = :s")
    run("DELETE FROM stock_movements WHERE store_id = :s")
    run("UPDATE stock_levels SET quantity = 0 WHERE store_id = :s AND quantity <> 0")

    if everything:
        run(
            "DELETE FROM personal_expense_payments WHERE store_id = :s OR expense_id IN "
            "(SELECT id FROM personal_expenses WHERE store_id = :s)"
        )
        for table in (
            "personal_expenses", "debt_closings", "capital_movements", "store_capital",
            "cash_movements",
        ):
            run(f"DELETE FROM {table} WHERE store_id = :s")
    else:
        # Quedan los movimientos manuales y los de arreglos o deudas que se conservan.
        run(
            "DELETE FROM cash_movements c WHERE c.store_id = :s AND c.reference_type IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM debt_payments p WHERE p.cash_movement_id = c.id) "
            "AND NOT EXISTS (SELECT 1 FROM personal_expenses e WHERE e.cash_movement_id = c.id) "
            "AND NOT EXISTS (SELECT 1 FROM maintenance_orders m "
            "                WHERE c.id IN (m.cash_movement_id, m.cost_movement_id) "
            "                OR (c.reference_type LIKE 'maintenance%' AND m.id = c.reference_id))"
        )
    run("DELETE FROM cash_closings WHERE store_id = :s")
    run("DELETE FROM cash_openings WHERE store_id = :s")

    if shared:
        # Otra tienda los tiene en una compra o venta suya: se ocultan sin romperla.
        db.execute(
            text(
                "UPDATE devices SET deleted_at = coalesce(deleted_at, now()), "
                "deleted_by = coalesce(deleted_by, :user), delete_keeps_expense = FALSE "
                "WHERE id IN :ids"
            ).bindparams(bindparam("ids", expanding=True)),
            {"user": actor.id, "ids": shared},
        )
    db.execute(
        text("DELETE FROM devices WHERE store_id = :s AND id <> ALL(:keep)"),
        {"s": store.id, "keep": shared},
    )
    run("UPDATE invoice_sequences SET next_number = 1 WHERE store_id = :s")
    db.expire_all()

    log_audit(
        db,
        user=actor,
        action="reset_store_data",
        entity_type="store",
        entity_id=store.id,
        store_id=store.id,
        details={**summary["counts"], "hidden_shared_devices": len(shared), "everything": everything},
    )
    db.flush()
    return {**summary, "hidden_shared_devices": len(shared)}
