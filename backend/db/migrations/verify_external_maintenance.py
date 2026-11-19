"""Verificación del mantenimiento externo (punto 1) y del cobro del arreglo.

Cubre: recibir teléfonos de afuera con datos mínimos (marca, modelo, color,
IMEI/serial y cliente), la factura imprimible del pago, el ingreso del arreglo al
cuadre de caja del día, la garantía previa que agrega el equipo al inventario y
el costo del arreglo sumado al precio de compra de un equipo propio.

Rollback total: nada se persiste.
"""

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import Category, Device, RepairType, Store, User
from services import cash_service, maintenance_service
from services.device_identity import category_kind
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
        check(name + " (HTTP " + str(status) + ")", exc.status_code == status)
        return
    except Exception as exc:  # noqa: BLE001
        print("FAIL " + name + " -> " + type(exc).__name__ + ": " + str(exc))
        errors.append(name)
        return
    print("FAIL " + name + " -> no levantó error")
    errors.append(name)


def money(value):
    return round(float(value or 0), 2)


def imei_for(index):
    body = "9914" + str(index).zfill(10)
    total = 0
    for position, digit in enumerate(reversed(body)):
        value = int(digit)
        if position % 2 == 0:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return body + str((10 - total % 10) % 10)


_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()

SUPER = None
INDEX = 0


def make_device(store, category, purchase, sale, extra=None):
    global INDEX
    INDEX += 1
    return inventory_service.create_device(
        db,
        SUPER,
        {
            "store_id": store.id,
            "category_id": category.id,
            "brand": "Monster QA",
            "model": "Externo " + str(INDEX),
            "imei": imei_for(INDEX),
            "purchase_price": purchase,
            "sale_price": sale,
            "condition": "nuevo",
            **(extra or {}),
        },
    )


try:
    from services import inventory_service

    SUPER = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(
        select(Store).where(Store.deleted_at.is_(None)).order_by(Store.id)
    ).first()
    phone_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "phone":
            phone_cat = cat
            break
    repair = db.scalars(
        select(RepairType)
        .where(RepairType.is_active.is_(True), RepairType.deleted_at.is_(None))
        .order_by(RepairType.id)
    ).first()
    if SUPER is None or store is None or phone_cat is None or repair is None:
        raise SystemExit("Faltan datos base (superadministrador, tienda, categoría o reparación).")

    technician = maintenance_service.create_technician(
        db, SUPER, {"store_id": store.id, "name": "QA Externo " + imei_for(1)[-4:], "phone": "3001112233"}
    )

    def external_payload(**overrides):
        global INDEX
        INDEX += 1
        data = {
            "store_id": store.id,
            "is_external": True,
            "technician_id": technician["id"],
            "repair_type_id": repair.id,
            "estimated_hours": 6,
            "external_brand": "Xiaomi",
            "external_model": "Redmi Note 13",
            "external_color": "Azul",
            "serial_kind": "imei",
            "external_serial": imei_for(INDEX),
            "customer_name": "Cliente Afuera",
            "customer_phone": "3001234567",
        }
        data.update(overrides)
        return data

    try:
        cash_service.open_cash(db, SUPER, {"store_id": store.id, "opening_amount": 0})
    except ApiError as exc:
        check("caja del día ya abierta o habilitada", exc.status_code == 409)

    # -------------------------------------------------- recibir equipo de afuera
    order = maintenance_service.create_maintenance(db, SUPER, external_payload())
    check("la orden es externa", order["is_external"] is True)
    check("no liga un equipo del inventario", order["device_id"] is None)
    check("guarda la marca externa", order["external_brand"] == "Xiaomi")
    check("guarda el modelo externo", order["external_model"] == "Redmi Note 13")
    check("guarda el color externo", order["external_color"] == "Azul")
    check("guarda un IMEI válido de 15 dígitos", len(order["external_serial"] or "") == 15)
    check("guarda el nombre del cliente", order["customer_name"] == "Cliente Afuera")
    check("guarda el teléfono del cliente", order["customer_phone"] == "3001234567")
    check("expone la ruta de la factura", order["invoice_path"] == f"/mantenimientos/{order['id']}/factura")
    check("el cobro inicial es cero", money(order["customer_charge"]) == 0.0)

    # ------------------------------------------------------------- validaciones
    expect_error(
        "exige el teléfono del cliente",
        lambda: maintenance_service.create_maintenance(
            db, SUPER, external_payload(customer_phone="")
        ),
        422,
    )
    expect_error(
        "exige la marca del equipo",
        lambda: maintenance_service.create_maintenance(
            db, SUPER, external_payload(external_brand="")
        ),
        422,
    )
    expect_error(
        "valida el IMEI cuando el identificador es imei",
        lambda: maintenance_service.create_maintenance(
            db, SUPER, external_payload(external_serial="12345")
        ),
        422,
    )
    serial_order = maintenance_service.create_maintenance(
        db, SUPER, external_payload(serial_kind="serial", external_serial="SN-LIBRE-001")
    )
    check("admite serial libre cuando no es IMEI", serial_order["serial_kind"] == "serial")

    expect_error(
        "agregar al inventario exige garantía previa",
        lambda: maintenance_service.create_maintenance(
            db, SUPER, external_payload(add_to_inventory=True, category_id=phone_cat.id)
        ),
        422,
    )

    # --------------------------------------------------------- filtro por origen
    externals = maintenance_service.list_maintenance(db, SUPER, store_id=store.id, origin="externo")
    internals = maintenance_service.list_maintenance(db, SUPER, store_id=store.id, origin="interno")
    check("el filtro externo devuelve las órdenes de afuera", any(o["id"] == order["id"] for o in externals))
    check("el filtro externo exclide las internas", all(o["is_external"] for o in externals))
    check("el filtro interno excluye las externas", all(not o["is_external"] for o in internals))
    expect_error(
        "el filtro de origen valida el valor",
        lambda: maintenance_service.list_maintenance(db, SUPER, store_id=store.id, origin="otra"),
        422,
    )

    # ------------------------------------------- cobro en efectivo al devolver
    before = cash_service.get_current(db, SUPER, store.id)
    before_expected = before["totals"]["expected_cash"]
    returned = maintenance_service.return_maintenance(
        db, SUPER, order["id"], {"cost": 40000, "customer_charge": 120000, "payment_method": "efectivo"}
    )
    after = cash_service.get_current(db, SUPER, store.id)
    check("la orden queda devuelta", returned["status"] == "devuelto")
    check("registra el cobro al cliente", money(returned["customer_charge"]) == 120000.0)
    check("registra la forma de pago", returned["payment_method"] == "efectivo")
    check("liga el movimiento de caja", returned["cash_movement_id"] is not None)
    check(
        "el arreglo entra al cuadre del día",
        money(after["totals"]["expected_cash"]) == money(before_expected + 120000),
    )
    check("no altera las ventas del día", money(after["sales"]["total"]) == money(before["sales"]["total"]))
    check(
        "el ingreso aparece en los movimientos",
        any(
            movement["reference_type"] == "maintenance" and movement["reference_id"] == order["id"]
            for movement in after["movements"]
        ),
    )

    invoice = maintenance_service.get_invoice_payload(db, SUPER, order["id"])
    check("la factura cobra el valor del arreglo", money(invoice["total"]) == 120000.0)
    check("la factura trae el color del equipo", invoice["order"]["external_color"] == "Azul")
    check("la factura trae el cliente", invoice["order"]["customer_name"] == "Cliente Afuera")

    # --------------------------------------------- cobro por transferencia (sin caja)
    transfer_order = maintenance_service.create_maintenance(db, SUPER, external_payload())
    before_transfer = cash_service.get_current(db, SUPER, store.id)
    returned_transfer = maintenance_service.return_maintenance(
        db, SUPER, transfer_order["id"], {"cost": 0, "customer_charge": 90000, "payment_method": "transferencia"}
    )
    after_transfer = cash_service.get_current(db, SUPER, store.id)
    check("el cobro por transferencia no entra a caja", returned_transfer["cash_movement_id"] is None)
    check(
        "la caja no cambia con transferencia",
        money(after_transfer["totals"]["expected_cash"]) == money(before_transfer["totals"]["expected_cash"]),
    )

    # --------------------------------- garantía previa que entra al inventario
    warranty_order = maintenance_service.create_maintenance(
        db,
        SUPER,
        external_payload(
            warranty_intake=True,
            add_to_inventory=True,
            category_id=phone_cat.id,
            sale_price=500000,
        ),
    )
    check("la garantía previa liga un equipo", warranty_order["device_id"] is not None)
    device = db.get(Device, warranty_order["device_id"])
    check("el equipo entra en servicio", device.status == "en_servicio")
    check("el equipo conserva la marca externa", device.brand == "Xiaomi")
    check("el equipo conserva el color externo", device.color == "Azul")
    check("el costo de entrada es cero", money(device.purchase_price) == 0.0)
    check("el precio de venta sugerido queda", money(device.sale_price) == 500000.0)
    check("la marca queda en la orden", warranty_order["added_to_inventory"] is True)

    returned_warranty = maintenance_service.return_maintenance(
        db, SUPER, warranty_order["id"], {"cost": 70000, "customer_charge": 150000, "payment_method": "efectivo"}
    )
    db.refresh(device)
    check("el equipo de garantía vuelve al stock", device.status == "en_stock")
    check(
        "el arreglo suma al costo de compra",
        money(device.purchase_price) == 70000.0,
    )
    check("el cobro de la garantía va a caja", returned_warranty["cash_movement_id"] is not None)

    # ---------------------------------------- arreglo de equipo del inventario
    own = make_device(store, phone_cat, 300000, 600000)
    own_order = maintenance_service.create_maintenance(
        db,
        SUPER,
        {
            "store_id": store.id,
            "device_id": own["id"],
            "technician_id": technician["id"],
            "repair_type_id": repair.id,
            "estimated_hours": 4,
        },
    )
    check("la orden interna no es externa", own_order["is_external"] is False)
    own_before = cash_service.get_current(db, SUPER, store.id)
    maintenance_service.return_maintenance(db, SUPER, own_order["id"], {"cost": 50000})
    own_device = db.get(Device, own["id"])
    db.refresh(own_device)
    own_after = cash_service.get_current(db, SUPER, store.id)
    check("el equipo propio suma el arreglo al costo", money(own_device.purchase_price) == 350000.0)
    check("el arreglo propio sigue en stock", own_device.status == "en_stock")
    check(
        "el arreglo propio no ingresa a caja",
        money(own_after["totals"]["expected_cash"]) == money(own_before["totals"]["expected_cash"]),
    )
    check(
        "la factura interna cobra el costo técnico",
        money(maintenance_service.get_invoice_payload(db, SUPER, own_order["id"])["total"]) == 50000.0,
    )

    print("ERRORS:" + str(len(errors)))
finally:
    db.rollback()
    _ctx.pop()
    db.close()
