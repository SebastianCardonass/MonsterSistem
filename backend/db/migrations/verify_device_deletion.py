"""Verificación del borrado de equipos: permiso por usuario, motivo obligatorio
y efecto en el plante. Rollback total: nada se persiste.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import AuditLog, Category, Device, Store, User
from services import capital_service, debt_service, inventory_service, user_service
from services.device_identity import category_kind
from utils.errors import ApiError
from utils.serializers import serialize_user

db = get_session_factory()()
errors = []
REASON = "Se registró dos veces por error al montar el inventario"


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


def imei_for(index):
    body = "9914" + str(index).zfill(10)
    total = 0
    for position, digit in enumerate(reversed(body)):
        value = int(digit)
        if position % 2 == 0:
            value = value * 2 - 9 if value * 2 > 9 else value * 2
        total += value
    return body + str((10 - total % 10) % 10)


def device(index, cost):
    return inventory_service.create_device(db, SUPER, {
        "store_id": store.id, "category_id": phone.id, "brand": "Monster QA",
        "model": f"Borrar {index}", "imei": imei_for(index), "purchase_price": cost,
        "sale_price": 900_000, "condition": "nuevo",
    })


def purchases():
    db.flush()
    return float(capital_service._direct_device_purchases(db, store.id, SINCE))


def remove(actor, dev, kind="error_registro", reason=REASON):
    return inventory_service.delete_device(db, actor, dev["id"], {"kind": kind, "reason": reason})


def user(role, store_id, index):
    return user_service.create_user(db, SUPER, {
        "full_name": f"QA {role}", "email": f"qa-borrar-{index}@monster.test",
        "password": "ClaveQa12345", "role": role, "store_id": store_id,
        "can_delete_devices": role == "vendedor",
    })


try:
    SINCE = datetime.now(timezone.utc) - timedelta(days=1)
    SUPER = db.scalars(select(User).where(User.role == "superadministrador", User.deleted_at.is_(None))).first()
    stores = db.scalars(select(Store).where(Store.deleted_at.is_(None), Store.is_active)).all()
    store = stores[0]
    store.inventory_without_expense = False
    phone = next(c for c in db.scalars(select(Category).where(Category.deleted_at.is_(None)))
                 if category_kind(c) == "phone")
    admin = user("administrador", store.id, 1)
    seller = user("vendedor", store.id, 2)

    base = purchases()
    a, b = device(1, 300_000), device(2, 500_000)
    check("los ingresos se descuentan", purchases() - base == 800_000)

    expect_error("administrador sin permiso", lambda: remove(admin, a), 403)
    check("vendedor nunca queda con permiso", not seller.can_delete_devices)
    expect_error("vendedor", lambda: remove(seller, a), 403)
    expect_error("administrador no se da permiso a un vendedor",
                 lambda: user_service.update_user(db, admin, seller, {"can_delete_devices": True}), 403)
    user_service.update_user(db, SUPER, admin, {"can_delete_devices": True})
    check("el superadministrador da el permiso", serialize_user(db, admin)["can_delete_devices"])

    expect_error("sin motivo", lambda: remove(admin, a, reason=""), 422)
    expect_error("motivo corto", lambda: remove(admin, a, reason="porque sí"), 422)
    expect_error("motivo sin palabras", lambda: remove(admin, a, reason="x" * 40), 422)
    expect_error("sin decir qué pasó", lambda: remove(admin, a, kind=""), 422)

    row = db.get(Device, a["id"])
    for status in ("apartado", "vendido", "prestado", "en_servicio"):
        row.status = status
        expect_error(f"equipo {status}", lambda: remove(admin, a), 409)
    row.status = "en_stock"
    if len(stores) > 1:
        row.store_id = stores[1].id
        expect_error("equipo de otra tienda", lambda: remove(admin, a), 403)
        row.store_id = store.id

    remove(admin, a)
    check("error de registro: el costo vuelve al plante", purchases() - base == 500_000)
    remove(admin, b, kind="equipo_perdido", reason="Lo robaron de la vitrina el martes en la tarde")
    check("equipo perdido: el costo sigue descontado", purchases() - base == 500_000)
    ids = {d["id"] for d in inventory_service.list_devices(db, admin, limit=500)}
    check("ya no salen en el inventario", not ids & {a["id"], b["id"]})
    expect_error("no se borra dos veces", lambda: remove(admin, a), 404)

    listed = {d["id"]: d for d in inventory_service.list_deleted_devices(db, admin)}
    check("queda el motivo y quién lo borró",
          listed[a["id"]]["reason"] == REASON and listed[a["id"]]["deleted_by_name"] == admin.full_name)
    log = db.scalars(select(AuditLog).where(
        AuditLog.action == "delete_device", AuditLog.entity_id == a["id"])).first()
    check("queda en auditoría", log is not None and log.details["reason"] == REASON)
    check("el IMEI se puede volver a registrar", device(1, 300_000)["id"] != a["id"])

    c = device(3, 200_000)
    debt_service.create_debt(db, SUPER, {"device_id": c["id"], "total_amount": 200_000, "creditor_name": "Proveedor QA"})
    expect_error("equipo con deuda", lambda: remove(SUPER, c), 409)

    user_service.update_user(db, SUPER, admin, {"can_delete_devices": False})
    expect_error("al quitar el permiso ya no puede", lambda: remove(admin, c), 403)
    user_service.update_user(db, SUPER, admin, {"can_delete_devices": True})
    user_service.update_user(db, SUPER, admin, {"role": "vendedor"})
    check("al pasar a vendedor pierde el permiso", not admin.can_delete_devices)
finally:
    db.rollback()
    db.close()

print("\nTODO OK" if not errors else f"\nFALLAS: {errors}")
raise SystemExit(bool(errors))
