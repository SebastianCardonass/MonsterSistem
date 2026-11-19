"""Verificacion de sim_type + debt_pending con rollback total (sin persistir)."""

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import Category, Device, Store, User
from services import debt_service, inventory_service
from services.device_identity import category_kind

db = get_session_factory()()
errors = []

_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        errors.append(name)


try:
    actor = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(select(Store)).first()
    phone_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "phone":
            phone_cat = cat
            break
    check("categoria telefono existe", phone_cat is not None)

    device = inventory_service.create_device(
        db,
        actor,
        {
            "store_id": store.id,
            "category_id": phone_cat.id,
            "brand": "Apple",
            "model": "iPhone 14 Pro Max",
            "imei": "490154203237518",
            "sim_type": "fisica",
            "debt_pending": True,
            "sale_price": 2100000,
            "purchase_price": 0,
            "condition": "recibido",
        },
    )
    check("debt_pending conserva sale_price", float(device["sale_price"]) == 2100000.0)
    check("debt_pending deja costo de compra en 1", float(device["purchase_price"]) == 1.0)
    check("sim_type fisica expuesto", device["sim_type"] == "fisica")
    check("debt_pending expuesto", device["debt_pending"] is True)

    pending = debt_service.list_pending_devices(db, actor)
    check("aparece en lista de pendientes", any(d["id"] == device["id"] for d in pending))

    try:
        debt_service.define_device_debt(
            db,
            actor,
            device["id"],
            {"purchase_price": 500000, "debt_amount": 600000, "creditor_name": "X"},
        )
        check("deuda mayor que costo rechazada", False)
    except Exception:
        check("deuda mayor que costo rechazada", True)

    debt = debt_service.define_device_debt(
        db,
        actor,
        device["id"],
        {
            "purchase_price": 500000,
            "debt_amount": 300000,
            "creditor_name": "Juan Perez",
            "due_date": "2026-12-01",
        },
    )
    dev = db.get(Device, device["id"])
    check("deuda creada por 300000", float(debt["total_amount"]) == 300000.0)
    check("flag debt_pending limpio", dev.debt_pending is False)
    check("costo de compra actualizado", float(dev.purchase_price) == 500000.0)
    check(
        "ya no aparece en pendientes",
        device["id"] not in [d["id"] for d in debt_service.list_pending_devices(db, actor)],
    )

    try:
        inventory_service.create_device(
            db,
            actor,
            {
                "store_id": store.id,
                "category_id": phone_cat.id,
                "brand": "Samsung",
                "model": "Galaxy S23",
                "imei": "356938035643809",
                "sim_type": "esim",
                "condition": "nuevo",
            },
        )
        check("sim_type invalido rechazado", False)
    except Exception:
        check("sim_type invalido rechazado", True)

    # La deuda ya quedó registrada, así que el flag de pendiente no se reabre.
    blocked = None
    try:
        inventory_service.update_device(
            db, actor, device["id"], {"sim_type": "digital", "debt_pending": True}
        )
    except Exception as exc:  # noqa: BLE001
        blocked = exc
    check("no reabre deuda pendiente con deuda activa", getattr(blocked, "status_code", None) == 409)

    upd = inventory_service.update_device(db, actor, device["id"], {"sim_type": "digital"})
    check("update sim_type digital", upd["sim_type"] == "digital")
    check(
        "el costo de la deuda registrada se conserva",
        float(db.get(Device, device["id"]).purchase_price) == 500000.0,
    )
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
