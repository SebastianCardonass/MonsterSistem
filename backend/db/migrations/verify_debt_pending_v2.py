"""Verificacion de la semantica actual de debt_pending (costo=1, venta libre).

Rollback total: nada se persiste.
"""

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import Category, Device, Store, User
from services import debt_service, inventory_service
from services.device_identity import category_kind
from utils.errors import ApiError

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

    device = inventory_service.create_device(
        db,
        actor,
        {
            "store_id": store.id,
            "category_id": phone_cat.id,
            "brand": "Samsung",
            "model": "Galaxy S24",
            "imei": "110311111111116",
            "sim_type": "fisica",
            "debt_pending": True,
            "sale_price": 2500000,
            "condition": "recibido",
        },
    )
    check("costo forzado a 1", float(device["purchase_price"]) == 1.0)
    check("precio de venta editable", float(device["sale_price"]) == 2500000.0)
    check("sim_type fisica", device["sim_type"] == "fisica")
    check("debt_pending activo", device["debt_pending"] is True)

    pending = debt_service.list_pending_devices(db, actor)
    check("listo en pendientes", any(d["id"] == device["id"] for d in pending))

    debt = debt_service.define_device_debt(
        db,
        actor,
        device["id"],
        {"purchase_price": 1800000, "debt_amount": 900000, "creditor_name": "Proveedor"},
    )
    dev = db.get(Device, device["id"])
    check("deuda creada", float(debt["total_amount"]) == 900000.0)
    check("costo real guardado", float(dev.purchase_price) == 1800000.0)
    check("flag limpio", dev.debt_pending is False)

    # Con la deuda ya registrada, el flag de "pendiente" no se reabre: se gestiona
    # desde el módulo Deudas.
    try:
        inventory_service.update_device(
            db, actor, device["id"], {"debt_pending": True, "sale_price": 3000000}
        )
        check("rechaza reabrir deuda pendiente con deuda activa", False)
    except ApiError as exc:
        check("rechaza reabrir deuda pendiente con deuda activa", exc.status_code == 409)
    upd = inventory_service.update_device(db, actor, device["id"], {"sale_price": 3000000})
    check(
        "el costo de la deuda registrada no se pisar",
        float(db.get(Device, device["id"]).purchase_price) == 1800000.0,
    )
    check("update conserva venta", float(upd["sale_price"]) == 3000000.0)
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
