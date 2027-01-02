"""Verificación de clientes independientes por tienda.

Necesita dos tiendas activas. Rollback total: nada se persiste.
"""

from types import SimpleNamespace

from sqlalchemy import select, text

from app import create_app
from database import get_session_factory
from models import Debt, Device, Layaway, Person, Sale, Store, User
from services import (
    cash_service, debt_service, inventory_service, layaway_service, loan_service,
    purchase_service, sales_service, warranty_service,
)
from models import Category
from utils.errors import ApiError

db = get_session_factory()()
errors = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        errors.append(name)


def expect_error(name, fn, status):
    try:
        fn()
    except ApiError as exc:
        check(f"{name} (HTTP {status})", exc.status_code == status, f"{exc.status_code} {exc}")
        return
    check(name + " -> no levantó error", False)


create_app().test_request_context().push()
SUPER = db.scalars(select(User).where(User.role == "superadministrador", User.deleted_at.is_(None))).first()
A, B = db.scalars(
    select(Store).where(Store.is_active.is_(True), Store.deleted_at.is_(None)).order_by(Store.id)
).all()[:2]
phone_cat = db.scalars(select(Category).where(Category.control_type == "serializado", Category.allows_used.is_(True))).first()


def seller_of(store):
    """Administrador simulado de una sola tienda."""
    return SimpleNamespace(
        id=SUPER.id, role="administrador", store_id=store.id, home_store_id=store.id,
        full_name="QA", permissions={}, _active_store_id=None,
    )


ADMIN_A, ADMIN_B = seller_of(A), seller_of(B)
DOC, SUP_DOC = "99887766551", "99887766552"


def imei_for(index):
    body = "9914" + str(index).zfill(10)
    total = 0
    for position, digit in enumerate(reversed(body)):
        value = int(digit) * (2 if position % 2 == 0 else 1)
        total += value - 9 if value > 9 else value
    return body + str((10 - total % 10) % 10)


def device(store, index):
    return inventory_service.create_device(db, SUPER, {
        "store_id": store.id, "category_id": phone_cat.id, "brand": "Monster QA",
        "model": f"Cliente {index}", "imei": imei_for(index), "purchase_price": 100_000,
        "sale_price": 300_000, "condition": "nuevo",
    })


def sale_body(store, index, **buyer):
    return {
        "store_id": store.id, "payment_method": "efectivo", "talonario_number": f"QA{index}", **buyer,
        "items": [{"item_type": "device", "device_id": device(store, index)["id"], "quantity": 1, "unit_price": 300_000}],
    }


def ids(actor, **kw):
    return {p.id for p in purchase_service.list_people(db, actor, limit=500, **kw)}


for shop in (A, B):
    if db.execute(text("SELECT 1 FROM cash_openings WHERE store_id=:s AND business_date=(now() at time zone :z)::date"),
                  {"s": shop.id, "z": shop.timezone}).first() is None:
        cash_service.open_cash(db, SUPER, {"store_id": shop.id, "opening_amount": 0})
db.flush()

form = {"document_number": DOC, "first_name": "Cliente", "last_name": "Prueba", "phone": "3001112233"}
ana = purchase_service.create_person(db, ADMIN_A, form)
check("el cliente nuevo queda en la tienda de quien lo registra", ana.store_id == A.id)
check("la tienda A lo ve", ana.id in ids(ADMIN_A, search=DOC))
check("la tienda B no lo ve", ana.id not in ids(ADMIN_B, search=DOC))
check("superadministrador filtrando por B no lo ve", ana.id not in ids(SUPER, store_id=B.id))
check("superadministrador sin filtro lo ve", ana.id in ids(SUPER, search=DOC))
expect_error("B no abre la ficha de A", lambda: purchase_service.get_person_for_actor(db, ADMIN_B, ana.id), 404)
expect_error("B no lista con la tienda A", lambda: ids(ADMIN_B, store_id=A.id), 403)
expect_error("B no registra en la tienda A", lambda: purchase_service.create_person(db, ADMIN_B, {**form, "store_id": A.id}), 403)
expect_error("cédula repetida en la misma tienda", lambda: purchase_service.create_person(db, ADMIN_A, form), 409)
expect_error("superadministrador debe indicar tienda", lambda: purchase_service.create_person(db, SUPER, form), 422)

expect_error("venta en B con cliente de A", lambda: sales_service.create_sale(db, SUPER, sale_body(B, 1, person_id=ana.id)), 422)
sale = sales_service.create_sale(db, SUPER, sale_body(B, 2, person={**form, "first_name": "Otra"}))
beto = db.get(Person, db.get(Sale, sale["id"]).person_id)
check("la misma cédula en B crea otra ficha", beto.id != ana.id and beto.store_id == B.id)
check("la ficha de A no cambia", ana.first_name == "Cliente")
sale = sales_service.create_sale(db, SUPER, sale_body(A, 3, person=form))
check("en A se reutiliza la ficha de A", db.get(Sale, sale["id"]).person_id == ana.id)

expect_error("apartado en B con cliente de A", lambda: layaway_service.create_layaway(db, SUPER, {
    "store_id": B.id, "device_id": device(B, 4)["id"], "person_id": ana.id,
    "agreed_price": 300_000, "deposit_amount": 50_000}), 422)
lay = layaway_service.create_layaway(db, SUPER, {
    "store_id": B.id, "device_id": device(B, 5)["id"], "person_id": beto.id,
    "agreed_price": 300_000, "deposit_amount": 50_000})
check("apartado en B con cliente de B", db.get(Layaway, lay["id"]).person_id == beto.id)
expect_error("préstamo en B con persona de A", lambda: loan_service.create_loan(db, SUPER, {
    "store_id": B.id, "loan_type": "persona", "person_id": ana.id, "items": []}), 422)
expect_error("garantía en B con cliente de A", lambda: warranty_service.create_claim(db, SUPER, {
    "store_id": B.id, "is_pre_system": True, "device_id": device(B, 6)["id"],
    "person_id": ana.id, "reported_fault": "No enciende"}), 422)
expect_error("compra de usado en B a persona de A", lambda: purchase_service.create_used_purchase(db, SUPER, {
    "store_id": B.id, "person_id": ana.id, "items": [{}]}), 422)

supplier = purchase_service.create_person(db, ADMIN_A, {
    "document_number": SUP_DOC, "first_name": "Proveedor", "last_name": "QA", "is_supplier": True, "is_customer": False})
check("el proveedor queda compartido", supplier.store_id is None)
check("A y B ven al proveedor", supplier.id in ids(ADMIN_A, is_supplier=True) & ids(ADMIN_B, is_supplier=True))
check("B ve al proveedor en Deudas", supplier.id in {
    r["creditor_person_id"] for r in debt_service.get_debts_by_supplier(db, SUPER, store_id=B.id, include_all_people=True)})
debt = debt_service.create_debt(db, SUPER, {
    "store_id": B.id, "device_id": device(B, 7)["id"], "creditor_person_id": supplier.id, "total_amount": 10_000})
check("deuda en B con proveedor compartido", db.get(Debt, debt["id"]).creditor_person_id == supplier.id)
expect_error("deuda en B con persona de A", lambda: debt_service.create_debt(db, SUPER, {
    "store_id": B.id, "device_id": device(B, 8)["id"], "creditor_person_id": ana.id, "total_amount": 10_000}), 422)
sale = sales_service.create_sale(db, SUPER, sale_body(A, 9, person_id=supplier.id))
own = db.get(Person, db.get(Sale, sale["id"]).person_id)
check("el proveedor que compra recibe ficha propia en A", own.id != supplier.id and own.store_id == A.id)
found = ids(ADMIN_A, search=SUP_DOC)
check("en A sale una sola vez", found == {own.id}, found)
check("en B sigue saliendo el proveedor", ids(ADMIN_B, search=SUP_DOC) == {supplier.id})

purchase_service.delete_person(db, ADMIN_A, own)
db.flush()
again = purchase_service.create_person(db, ADMIN_A, {**form, "document_number": SUP_DOC})
check("se puede registrar de nuevo un cliente borrado", again.id != own.id)

db.rollback()
db.close()
print("\nTODO OK" if not errors else f"\nFALLARON {len(errors)}: {errors}")
raise SystemExit(bool(errors))
