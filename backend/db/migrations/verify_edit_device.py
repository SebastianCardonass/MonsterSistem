"""Verificacion de la edicion de dispositivos (admin/superadmin).

Rollback total: nada se persiste en produccion.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import create_app
from database import get_session_factory
from models import Category, Device, Store, User
from services import debt_service, inventory_service
from services.device_identity import category_kind
from utils.errors import ApiError
from utils.permissions import has_permission

db = get_session_factory()()
errors = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        errors.append(name)


def imei_for(seq):
    base = "3527" + str(seq).zfill(10)
    digits = [int(c) for c in base]
    total = 0
    for index, digit in enumerate(digits):
        if index % 2 == 1:
            doubled = digit * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += digit
    return base + str((10 - (total % 10)) % 10)


_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()

try:
    actor = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(select(Store).order_by(Store.id)).first()
    phone_cat = tablet_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        kind = category_kind(cat)
        if kind == "phone" and phone_cat is None:
            phone_cat = cat
        elif kind == "tablet" and tablet_cat is None:
            tablet_cat = cat

    device = inventory_service.create_device(
        db,
        actor,
        {
            "store_id": store.id,
            "category_id": phone_cat.id,
            "brand": "Apple",
            "model": "iPhone 14 Pro Max",
            "imei": imei_for(1),
            "sim_type": "fisica",
            "purchase_price": 1800000,
            "sale_price": 2500000,
            "condition": "recibido",
        },
    )
    device_id = device["id"]

    upd = inventory_service.update_device(
        db,
        actor,
        device_id,
        {
            "brand": "Apple",
            "model": "iPhone 15 Pro Max",
            "color": "Titanio Natural",
            "memory_gb": 512,
            "battery_percent": 92,
            "condition": "exhibicion",
            "sim_type": "digital",
            "repair_pending": True,
            "purchase_price": 2000000,
            "sale_price": 3100000,
            "observations": "Editado despues de registrado",
        },
    )
    check("modelo editado", upd["model"] == "iPhone 15 Pro Max")
    check("color editado", upd["color"] == "Titanio Natural")
    check("memoria editada", upd["memory_gb"] == 512)
    check("bateria editada", upd["battery_percent"] == 92)
    check("condicion editada", upd["condition"] == "exhibicion")
    check("SIM editada", upd["sim_type"] == "digital")
    check("reparacion marcada", upd["repair_pending"] is True)
    check("costo editado", float(upd["purchase_price"]) == 2000000.0)
    check("venta editada", float(upd["sale_price"]) == 3100000.0)
    check("observaciones editadas", upd["observations"] == "Editado despues de registrado")
    check("IMEI no cambia", upd["imei"] == device["imei"])

    partial = inventory_service.update_device(db, actor, device_id, {"sale_price": 2750000})
    check("venta parcial actualizada", float(partial["sale_price"]) == 2750000.0)
    check("resto intacto", partial["model"] == "iPhone 15 Pro Max" and partial["sim_type"] == "digital")

    ignored = inventory_service.update_device(
        db, actor, device_id, {"imei": "999999999999999", "store_id": 999999}
    )
    check("imei/store_id ignorados", ignored["imei"] == device["imei"])
    check("tienda intacta", int(ignored["store_id"]) == int(store.id))

    cleared = inventory_service.update_device(db, actor, device_id, {"sim_type": None})
    check("SIM limpiada", cleared["sim_type"] is None)

    if tablet_cat is not None:
        switched = inventory_service.update_device(
            db, actor, device_id, {"category_id": tablet_cat.id, "sim_type": "fisica"}
        )
        check("SIM nula fuera de telefonos", switched["sim_type"] is None)
        inventory_service.update_device(
            db, actor, device_id, {"category_id": phone_cat.id, "sim_type": "digital"}
        )

    forced = inventory_service.update_device(db, actor, device_id, {"debt_pending": True})
    row = db.get(Device, device_id)
    check("deuda pendiente baja costo a 1", float(row.purchase_price) == 1.0)
    check("venta sigue editable con deuda pendiente", float(forced["sale_price"]) == 2750000.0)
    # autoflush=False: el UPDATE solo llega a la BD al hacer flush (en la app
    # lo hace el commit de la petición), así que aquí se fuerza antes de listar.
    db.flush()
    check("aparece en pendientes", any(d["id"] == device_id for d in debt_service.list_pending_devices(db, actor)))

    released = inventory_service.update_device(
        db, actor, device_id, {"debt_pending": False, "purchase_price": 1900000}
    )
    check("quitar deuda devuelve el costo", float(released["purchase_price"]) == 1900000.0)

    again = inventory_service.update_device(db, actor, device_id, {"debt_pending": True})
    check("reabrir deuda pendiente permitida", again["debt_pending"] is True)

    debt_service.define_device_debt(
        db,
        actor,
        device_id,
        {"purchase_price": 1950000, "debt_amount": 800000, "creditor_name": "Proveedor X"},
    )
    try:
        inventory_service.update_device(db, actor, device_id, {"debt_pending": True})
        check("rechaza reabrir deuda ya registrada", False)
    except ApiError as exc:
        check("rechaza reabrir deuda ya registrada", exc.status_code == 409)

    admin = db.scalars(
        select(User).where(
            User.role == "administrador",
            User.deleted_at.is_(None),
            User.store_id == store.id,
        )
    ).first()
    if admin is None:
        admin = User(
            email="verify.admin.%s@monster.test" % device_id,
            full_name="Admin de prueba",
            password_hash="x",
            role="administrador",
            store_id=store.id,
            is_active=True,
        )
        db.add(admin)
        db.flush()
    admin_update = inventory_service.update_device(
        db, admin, device_id, {"sale_price": 2999000}
    )
    check("administrador edita", float(admin_update["sale_price"]) == 2999000.0)

    other_store = db.scalars(
        select(Store).where(Store.id != store.id).order_by(Store.id)
    ).first()
    if other_store is None:
        other_store = Store(name="Tienda verificacion", code="VRFA")
        db.add(other_store)
        db.flush()
    foreign = inventory_service.create_device(
        db,
        actor,
        {
            "store_id": other_store.id,
            "category_id": phone_cat.id,
            "brand": "Xiaomi",
            "model": "Redmi Note 13",
            "imei": imei_for(2),
            "sale_price": 900000,
        },
    )
    try:
        inventory_service.update_device(db, admin, foreign["id"], {"sale_price": 1})
        check("administrador no edita otra tienda", False)
    except ApiError as exc:
        check("administrador no edita otra tienda", exc.status_code == 403)
    try:
        inventory_service.update_device(db, actor, foreign["id"], {"sale_price": 1000000})
        check("superadmin edita cualquier tienda", True)
    except ApiError:
        check("superadmin edita cualquier tienda", False)

    vendedor = db.scalars(select(User).where(User.role == "vendedor")).first()
    who = vendedor if vendedor is not None else User(email="v", full_name="v", password_hash="v", role="vendedor")
    check("vendedor sin permiso inventory", has_permission(who, "inventory") is False)
    check("administrador con permiso inventory", has_permission(admin, "inventory") is True)

    try:
        inventory_service.update_device(db, actor, 10 ** 9, {"sale_price": 1})
        check("equipo inexistente 404", False)
    except ApiError as exc:
        check("equipo inexistente 404", exc.status_code == 404)
except IntegrityError as exc:
    print("INTEGRITY: " + str(exc).splitlines()[0])
    errors.append("integrity")
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
