"""Verificación del borrado de inventario y ventas de una tienda.

Necesita una base de desarrollo con seed. Rollback total: nada se persiste.
"""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BACKEND / "python"), str(BACKEND)]

from sqlalchemy import select, text  # noqa: E402

from app import create_app  # noqa: E402
from database import get_session_factory  # noqa: E402
from models import Store, User  # noqa: E402
from services import store_reset_service as reset  # noqa: E402
from utils.errors import ApiError  # noqa: E402

errors = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if not cond else ""))
    if not cond:
        errors.append(name)


create_app().test_request_context().push()
db = get_session_factory()()


def one(sql, **params):
    return db.execute(text(sql), params).scalar()


def snapshot(store_id):
    """Huella de todas las filas de una tienda y de las tablas que no se tocan."""
    result = {}
    for table in db.execute(text(
        "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
        "AND column_name = 'store_id' ORDER BY 1"
    )).scalars().all():
        result[table] = one(
            f"SELECT md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM {table} t WHERE store_id = :s",
            s=store_id,
        )
    for table in ("users", "user_stores", "people", "catalog_products", "categories", "settings", "technicians"):
        result["todo " + table] = one(
            f"SELECT md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM {table} t"
        )
    return result


def scenario(a, b, super_id):
    """Casos que el seed no trae: documentos cruzados, apartado, deudas, gastos y caja."""
    db.execute(text("UPDATE loans SET status = 'devuelto', returned_at = now() "
                    "WHERE loan_type = 'entre_tiendas' AND status IN ('pendiente_recepcion', 'abierto')"))
    device = "SELECT id FROM devices WHERE store_id = :s AND deleted_at IS NULL ORDER BY id"
    a_devices = db.execute(text(device), {"s": a}).scalars().all()
    person = one("SELECT min(id) FROM people")
    # Comprado por B y hoy en A: no se puede eliminar sin romper la compra de B.
    purchase_b = one("INSERT INTO purchases (store_id, purchase_type, person_id, user_id) "
                     "VALUES (:b, 'usado', :p, :u) RETURNING id", b=b, p=person, u=super_id)
    db.execute(text("INSERT INTO purchase_items (purchase_id, device_id, description) VALUES (:p, :d, 'QA')"),
               {"p": purchase_b, "d": a_devices[0]})
    free = one("SELECT d.id FROM devices d WHERE store_id = :s AND deleted_at IS NULL AND id <> :x "
               "AND NOT EXISTS (SELECT 1 FROM layaways l WHERE l.device_id = d.id) ORDER BY id DESC LIMIT 1",
               s=a, x=a_devices[0])
    layaway = one("INSERT INTO layaways (store_id, device_id, person_id, agreed_price, deposit_amount, "
                  "payment_method, expires_at, created_by) VALUES (:a, :d, :p, 500, 100, 'efectivo', now(), :u) "
                  "RETURNING id", a=a, d=free, p=person, u=super_id)
    sale = one("SELECT min(id) FROM sales WHERE store_id = :a", a=a)
    db.execute(text("UPDATE sales SET layaway_id = :l WHERE id = :s"), {"l": layaway, "s": sale})
    db.execute(text("UPDATE layaways SET sale_id = :s, status = 'completado' WHERE id = :l"), {"l": layaway, "s": sale})

    def debt(device_id, name):
        debt_id = one("INSERT INTO debts (store_id, device_id, creditor_name, description, total_amount, paid_amount) "
                      "VALUES (:a, :d, :n, :n, 100, 10) RETURNING id", a=a, d=device_id, n=name)
        cash = one("INSERT INTO cash_movements (store_id, user_id, business_date, movement_type, concept, amount, "
                   "reference_type) VALUES (:a, :u, current_date, 'egreso', :n, 10, 'debt_payment') RETURNING id",
                   a=a, u=super_id, n=name)
        db.execute(text("INSERT INTO debt_payments (debt_id, store_id, amount, cash_movement_id, user_id) "
                        "VALUES (:d, :a, 10, :c, :u)"), {"d": debt_id, "a": a, "c": cash, "u": super_id})

    debt(free, "deuda de equipo")
    debt(None, "deuda suelta")
    db.execute(text("INSERT INTO personal_expenses (store_id, user_id, description, amount) VALUES (:a, :u, 'QA', 5)"),
               {"a": a, "u": super_id})
    db.execute(text("INSERT INTO store_capital (store_id, capital_type, base_amount) VALUES (:a, 'accesorios', 5) "
                    "ON CONFLICT DO NOTHING"), {"a": a})
    return a_devices[0], purchase_b


STORE_TABLES = ("sales", "purchases", "stock_movements", "warranty_claims", "layaways", "device_photos",
                "cash_openings", "cash_closings")

try:
    a, b = db.scalars(select(Store).where(Store.deleted_at.is_(None)).order_by(Store.id).limit(2)).all()
    boss = db.scalars(select(User).where(User.role == "superadministrador")).first()
    admin = db.scalars(select(User).where(User.role == "administrador")).first()

    for actor, confirmations, status in ((admin, 3, 403), (boss, 2, 422), (boss, None, 422), (boss, True, 422)):
        try:
            reset.reset_store(db, actor, a, confirmations=confirmations)
            check("debía rechazarse", False)
        except ApiError as exc:
            check(f"rechaza {actor.role} con {confirmations} confirmaciones", exc.status_code == status, exc)

    for everything in (False, True):
        label = "reinicio completo" if everything else "botón"
        nested = db.begin_nested()
        shared, purchase_b = scenario(a.id, b.id, boss.id)
        loan = one("SELECT min(id) FROM loans WHERE loan_type = 'entre_tiendas'")
        if loan:
            db.execute(text("UPDATE loans SET status = 'abierto' WHERE id = :l"), {"l": loan})
            try:
                reset.reset_store(db, boss, a, confirmations=3, everything=everything)
                check(f"{label}: préstamo abierto", False)
            except ApiError as exc:
                check(f"{label}: préstamo abierto entre tiendas lo impide", exc.status_code == 409, exc)
            db.execute(text("UPDATE loans SET status = 'devuelto' WHERE id = :l"), {"l": loan})
            db.execute(text("DELETE FROM device_events WHERE store_id = :b AND loan_id IS NOT NULL"), {"b": b.id})
        before = snapshot(b.id)
        levels = one("SELECT count(*) FROM stock_levels WHERE store_id = :s", s=a.id)
        result = reset.reset_store(db, boss, a, confirmations=3, everything=everything)
        after = snapshot(b.id)
        changed = [key for key in before if before[key] != after[key]]
        check(f"{label}: la otra tienda y lo compartido quedan iguales", not changed, changed)
        for table in STORE_TABLES:
            check(f"{label}: {table} vacía", one(f"SELECT count(*) FROM {table} WHERE store_id = :s", s=a.id) == 0)
        check(f"{label}: no quedan equipos visibles",
              one("SELECT count(*) FROM devices WHERE store_id = :s AND deleted_at IS NULL", s=a.id) == 0)
        check(f"{label}: el equipo comprado por la otra tienda solo se oculta",
              result["hidden_shared_devices"] == 1
              and one("SELECT device_id FROM purchase_items WHERE purchase_id = :p", p=purchase_b) == shared)
        check(f"{label}: accesorios en cero, con sus filas",
              one("SELECT coalesce(sum(quantity), 0) FROM stock_levels WHERE store_id = :s", s=a.id) == 0
              and one("SELECT count(*) FROM stock_levels WHERE store_id = :s", s=a.id) == levels)
        check(f"{label}: el consecutivo vuelve a 1",
              one("SELECT next_number FROM invoice_sequences WHERE store_id = :s", s=a.id) == 1)
        kept = 0 if everything else 1
        for table in ("debts", "debt_payments", "personal_expenses"):
            count = one(f"SELECT count(*) FROM {table} WHERE store_id = :s", s=a.id)
            check(f"{label}: {table} {'borradas' if everything else 'sueltas conservadas'}",
                  count == 0 if everything else count >= kept, count)
        check(f"{label}: caja de la deuda conservada",
              one("SELECT count(*) FROM cash_movements WHERE store_id = :s AND concept = 'deuda suelta'", s=a.id) == kept)
        check(f"{label}: caja de la deuda del equipo borrada",
              one("SELECT count(*) FROM cash_movements WHERE store_id = :s AND concept = 'deuda de equipo'", s=a.id) == 0)
        check(f"{label}: queda en auditoría",
              one("SELECT count(*) FROM audit_log WHERE action = 'reset_store_data' AND store_id = :s", s=a.id) >= 1)
        nested.rollback()
        db.expire_all()
finally:
    db.rollback()
    db.close()

print("\nTODO OK" if not errors else f"\nFALLAS: {errors}")
raise SystemExit(bool(errors))
