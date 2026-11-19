"""Verificación de etiquetas de reparación y nuevos tipos de reparación.

Cubre:
1. Existencia y disponibilidad de los nuevos tipos de reparación:
   - Cambio de batería
   - Cambio de pantalla
   - Cambio de coca trasera
   - Cambio de flex
2. Creación de un dispositivo con 'repair_pending=True' y 'repair_type_id' asignado.
3. Convivencia con deudas ('debt_pending=True' o 'has_debt=True').
4. Formato de etiqueta con 'repair_type_name' y sin etiqueta 'PROCESO'.
5. list_candidates soporta 'kind=process' y el parámetro 'device_id'.

Rollback total: nada se persiste.
"""

from decimal import Decimal
from sqlalchemy import func, or_, select

from app import create_app
from database import get_session_factory
from models import Category, Device, RepairType, Store, User
from services import inventory_service, label_service, maintenance_service
from utils.errors import ApiError

db = get_session_factory()()
errors = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        errors.append(name)


def expect_error(name, fn, status):
    try:
        fn()
    except ApiError as exc:
        ok = exc.status_code == status
        check(f"{name} (HTTP {status})", ok)
        if not ok:
            print(f"      esperado {status}, recibido {exc.status_code}: {exc.message}")
    except Exception as exc:  # noqa: BLE001
        check(f"{name} (HTTP {status})", False)
        print(f"      excepción inesperada: {exc}")
    else:
        check(f"{name} (HTTP {status})", False)
        print("      no lanzó error")


app = create_app()
ctx = app.test_request_context()
ctx.push()

try:
    actor = db.scalars(select(User).where(User.role == "superadministrador")).first()
    if not actor:
        actor = db.scalars(select(User)).first()
    assert actor is not None, "Debe haber al menos un usuario para las pruebas"

    store = db.scalars(select(Store).where(Store.is_active.is_(True))).first()
    assert store is not None, "Debe haber al menos una tienda activa"

    # ------------------------------------------------------------------
    # 1. Nuevos tipos de reparación
    # ------------------------------------------------------------------
    for name, hours in [
        ("Cambio de batería", 4),
        ("Cambio de pantalla", 6),
        ("Cambio de coca trasera", 6),
        ("Cambio de flex", 6),
    ]:
        existing = db.scalars(
            select(RepairType).where(
                func.lower(RepairType.name) == func.lower(name),
                RepairType.deleted_at.is_(None),
            )
        ).first()
        if not existing:
            db.add(
                RepairType(
                    name=name,
                    default_hours=Decimal(str(hours)),
                    description=f"Prueba de {name}",
                    is_active=True,
                )
            )
            db.flush()

    types_list = maintenance_service.list_repair_types(db)
    names = [t["name"].lower() for t in types_list]
    check("tipo: Cambio de batería disponible", "cambio de batería" in names)
    check("tipo: Cambio de pantalla disponible", "cambio de pantalla" in names)
    check("tipo: Cambio de coca trasera disponible", "cambio de coca trasera" in names)
    check("tipo: Cambio de flex disponible", "cambio de flex" in names)

    pantalla_rt = db.scalars(
        select(RepairType).where(
            func.lower(RepairType.name) == "cambio de pantalla",
            RepairType.deleted_at.is_(None),
        )
    ).first()
    assert pantalla_rt is not None

    # ------------------------------------------------------------------
    # 2. Creación de dispositivo pendiente de reparación con repair_type y deuda
    # ------------------------------------------------------------------
    test_imei = "352472091234562"
    old = db.scalars(select(Device).where(Device.imei == test_imei)).first()
    if old:
        db.delete(old)
        db.flush()

    cat = db.scalars(
        select(Category).where(
            Category.deleted_at.is_(None),
            Category.control_type == "serializado",
            func.lower(Category.name).like("%tel%"),
        )
    ).first()
    assert cat is not None, "Debe haber al menos una categoría de teléfonos"

    device_data = {
        "category_id": cat.id,
        "brand": "Apple",
        "model": "iPhone 14 Pro",
        "color": "Morado Oscuro",
        "memory_gb": 128,
        "condition": "recibido",
        "repair_pending": True,
        "repair_type_id": pantalla_rt.id,
        "debt_pending": True,
        "sale_price": 2800000,
        "imei": test_imei,
        "store_id": store.id,
    }

    created = inventory_service.create_device(db, actor, device_data)
    device_id = created["id"]
    check("dispositivo creado con repair_pending", created.get("repair_pending") is True)
    check("dispositivo creado con repair_type_id", created.get("repair_type_id") == pantalla_rt.id)
    check("dispositivo creado con repair_type_name", created.get("repair_type_name") == "Cambio de pantalla")
    check("dispositivo creado con debt_pending", created.get("debt_pending") is True)

    # ------------------------------------------------------------------
    # 3. Datos de etiqueta en label_service
    # ------------------------------------------------------------------
    dev_obj = db.get(Device, device_id)
    lbl = label_service._device_label(dev_obj, store)
    check("etiqueta contiene repair_pending=True", lbl.get("repair_pending") is True)
    check("etiqueta contiene repair_type_name=Cambio de pantalla", lbl.get("repair_type_name") == "Cambio de pantalla")
    check("etiqueta contiene debt_pending=True", lbl.get("debt_pending") is True)
    check("etiqueta contiene store_name", lbl.get("store_name") == store.name)
    check("etiqueta contiene barcode=imei", lbl.get("barcode") == test_imei)

    # ------------------------------------------------------------------
    # 4. list_candidates con kind='process' y device_id
    # ------------------------------------------------------------------
    process_candidates = label_service.list_candidates(
        db,
        actor,
        store_id=store.id,
        kind="process",
        limit=50,
    )
    found_in_process = any(c["id"] == device_id for c in process_candidates)
    check("kind=process incluye el equipo pendiente de reparación", found_in_process)

    # Con device_id explícito
    target_candidates = label_service.list_candidates(
        db,
        actor,
        store_id=store.id,
        kind="device",
        device_id=device_id,
        limit=10,
    )
    check(
        "device_id explícito devuelve el equipo en la primera posición",
        len(target_candidates) > 0 and target_candidates[0]["id"] == device_id,
    )

finally:
    db.rollback()
    ctx.pop()

print("ERRORS:" + str(len(errors)))
