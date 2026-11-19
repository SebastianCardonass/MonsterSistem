"""Verificacion de sim_type en compra de usados con rollback total."""

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import Category, Device, Person, Store, User
from services import purchase_service
from services.device_identity import category_kind

db = get_session_factory()()
errors = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        errors.append(name)


_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()

try:
    actor = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(select(Store)).first()
    phone_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "phone":
            phone_cat = cat
            break

    purchase = purchase_service.create_used_purchase(
        db,
        actor,
        {
            "store_id": store.id,
            "person": {
                "document_type": "CC",
                "document_number": "12345678",
                "first_name": "Prueba",
                "last_name": "Rollback",
            },
            "payment_method": "efectivo",
            "items": [
                {
                    "category_id": phone_cat.id,
                    "imei": "990000862471853",
                    "brand": "Apple",
                    "model": "iPhone 13",
                    "sim_type": "digital",
                    "purchase_price": 800000,
                    "sale_price": 1200000,
                    "condition": "recibido",
                }
            ],
        },
    )
    device = db.get(Device, purchase["items"][0]["device_id"]) if purchase.get("items") else None
    if device is None:
        device = db.scalars(
            select(Device).where(Device.imei == "990000862471853")
        ).first()
    check("compra creada con item", device is not None)
    check("sim_type digital en equipo", device is not None and device.sim_type == "digital")

    created_person = db.scalars(
        select(Person).where(Person.document_number == "12345678")
    ).first()
    check("persona de prueba creada", created_person is not None)
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
