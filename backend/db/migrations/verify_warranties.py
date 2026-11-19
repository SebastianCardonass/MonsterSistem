"""Verificación del módulo de Garantías sobre la base de datos real.

Cubre recepción, vigencia, cambio por inventario (con y sin diferencia),
movimiento de caja, estados, anulación y el enmascarado de costos del vendedor.
Rollback total: nada se persiste.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import CashMovement, Category, Device, Sale, Store, User
from services import (
    cash_service,
    inventory_service,
    maintenance_service,
    sales_service,
    warranty_service,
)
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


_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()

SUPER = None


def imei_for(index):
    body = "9911" + str(index).zfill(10)
    total = 0
    for position, digit in enumerate(reversed(body)):
        value = int(digit)
        if position % 2 == 0:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return body + str((10 - total % 10) % 10)


def new_device(store, category, index, cost, price, **extra):
    imei = imei_for(index)
    return inventory_service.create_device(
        db,
        SUPER,
        {
            "store_id": store.id,
            "category_id": category.id,
            "brand": "Monster QA",
            "model": "Garantía " + str(index),
            "imei": imei,
            "purchase_price": cost,
            "sale_price": price,
            "condition": "nuevo",
            **extra,
        },
    )


def sell(store, buyer, device):
    return sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": store.id,
            "payment_method": "efectivo",
            "talonario_number": "QA-GAR-01",
            "person": buyer,
            "items": [{"type": "device", "device_id": device["id"], "quantity": 1}],
        },
    )


def receive(device_id, fault):
    return warranty_service.create_claim(
        db, SUPER,
        {"device_id": device_id, "reported_fault": fault, "customer_name": "Cliente QA"},
    )


def age(db_session, sale_id, days):
    row = db_session.get(Sale, sale_id)
    row.created_at = datetime.now(timezone.utc) - timedelta(days=days)
    db_session.flush()


try:
    SUPER = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(select(Store).where(Store.deleted_at.is_(None))).first()
    phone_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "phone":
            phone_cat = cat
            break
    if SUPER is None or store is None or phone_cat is None:
        raise SystemExit("Faltan datos base (superadministrador, tienda o categoría teléfono).")

    SELLER = SimpleNamespace(role="vendedor", store_id=store.id, id=SUPER.id)
    buyer = {"document_type": "CC", "document_number": "991100002",
             "first_name": "Cliente", "last_name": "QA"}

    # La venta exige la caja del día abierta (guarda del módulo de caja).
    try:
        cash_service.open_cash(db, SUPER, {"store_id": store.id, "opening_amount": 0})
    except ApiError as exc:
        check("caja del día ya abierta", exc.status_code == 409)

    dev_a = new_device(store, phone_cat, 1, 1_000_000, 1_500_000)
    dev_b = new_device(store, phone_cat, 2, 1_300_000, 1_900_000)
    dev_c = new_device(store, phone_cat, 3, 500_000, 800_000)
    dev_d = new_device(store, phone_cat, 4, 700_000, 1_100_000)
    dev_f = new_device(store, phone_cat, 5, 800_000, 1_000_000)
    dev_e = new_device(store, phone_cat, 6, 600_000, 900_000)
    dev_pending = new_device(store, phone_cat, 7, 1, 1_200_000, debt_pending=True)
    dev_repair = new_device(store, phone_cat, 8, 950_000, 1_250_000, repair_pending=True)
    dev_g = new_device(store, phone_cat, 9, 650_000, 950_000)

    sale_a = sell(store, buyer, dev_a)
    sell(store, buyer, dev_d)
    sell(store, buyer, dev_f)
    sale_e = sell(store, buyer, dev_e)
    sell(store, buyer, dev_g)

    # ---------------------------------------------------------------- lookup
    info = warranty_service.lookup(db, SUPER, code=dev_a["imei"])
    check("lookup: equipo vendido dentro de vigencia", info["in_warranty"] is True)
    check("lookup: venta origen", info["sale"]["receipt_number"] == sale_a["receipt_number"])
    check("lookup: cliente precargado", info["customer_name"] == "Cliente QA")
    check("lookup: costo visible para super", info["purchase_price"] == 1_000_000)
    check("lookup: días restantes positivos", (info["days_left"] or 0) > 300)
    check("lookup: sin reclamo abierto", info["open_claim"] is None)
    check("lookup: cobertura por defecto", info["warranty_days"] >= 1)
    seller_info = warranty_service.lookup(db, SELLER, code=dev_a["imei"])
    check("lookup: costo oculto para vendedor", seller_info["purchase_price"] is None)
    expect_error("lookup: IMEI inexistente", lambda: warranty_service.lookup(db, SUPER, code="000000"), 404)

    # ------------------------------------------------------------------ alta
    claim = receive(dev_a["id"], "No enciende al cargar")
    check("alta: radicado GAR-", claim["claim_number"].startswith("GAR-" + store.code + "-"))
    row_a = db.get(Device, dev_a["id"])
    check("alta: vuelve al inventario", row_a.status == "en_stock")
    check("alta: queda pendiente de reparación", row_a.repair_pending is True)
    pendings = maintenance_service.list_pending_repairs(db, SUPER, store_id=store.id)
    check("alta: aparece en pendientes de reparación", any(d["id"] == dev_a["id"] for d in pendings))
    check("alta: diferencia inicial en cero", float(claim["difference"]) == 0)

    expect_error(
        "alta: reclamo duplicado bloqueado",
        lambda: receive(dev_a["id"], "Otra falla"),
        409,
    )
    expect_error(
        "alta: falla obligatoria",
        lambda: warranty_service.create_claim(db, SUPER, {"device_id": dev_d["id"], "customer_name": "X"}),
        422,
    )
    expect_error(
        "alta: equipo en stock no se puede reclamar",
        lambda: receive(dev_b["id"], "Sin venta"),
        409,
    )

    # ------------------------------------------------- disponibilidad cambio
    options = warranty_service.replacement_options(db, SUPER, claim["id"])
    ids = [option["id"] for option in options]
    check("cambio: ofrece equipos en stock", dev_b["id"] in ids and dev_c["id"] in ids)
    check("cambio: excluye el equipo recibido", dev_a["id"] not in ids)
    check("cambio: excluye pendiente de reparación", dev_repair["id"] not in ids)
    check("cambio: excluye deuda pendiente", dev_pending["id"] not in ids)
    by_id = {option["id"]: option for option in options}
    check("cambio: diferencia = costo entregado - costo recibido", by_id[dev_b["id"]]["difference"] == 300_000)
    check("cambio: sin diferencia si el entregado cuesta menos", by_id[dev_c["id"]]["difference"] == 0)
    seller_options = warranty_service.replacement_options(db, SELLER, claim["id"])
    check("cambio: vendedor no ve costos pero sí la diferencia",
          all(o["purchase_price"] is None for o in seller_options) and
          all(o["difference"] is not None for o in seller_options))

    masked = warranty_service.get_claim(db, SELLER, claim["id"])
    check("mascara: vendedor sin valores de compra",
          masked["credit_value"] is None and "purchase_price" not in (masked["device"] or {}))

    # ------------------------------------------------------------- intercambio
    expect_error(
        "cambio: la diferencia exige método de pago",
        lambda: warranty_service.exchange_device(db, SUPER, claim["id"], {"replacement_device_id": dev_b["id"]}),
        422,
    )
    cash_before = db.execute(
        select(CashMovement).where(CashMovement.reference_type == "warranty_claim")
    ).scalars().all()
    exchanged = warranty_service.exchange_device(
        db, SUPER, claim["id"],
        {"replacement_device_id": dev_b["id"], "payment_method": "efectivo"},
    )
    check("cambio: estado cambiado con cierre", exchanged["status"] == "cambiado" and exchanged["closed_at"] is not None)
    check("cambio: ambos lados a costo de compra",
          float(exchanged["credit_value"]) == 1_000_000 and float(exchanged["exchange_value"]) == 1_300_000)
    check("cambio: diferencia cobrada", float(exchanged["difference"]) == 300_000)
    movement = db.get(CashMovement, exchanged["cash_movement_id"])
    check("cambio: ingreso en caja por la diferencia",
          movement is not None and movement.movement_type == "ingreso" and float(movement.amount) == 300_000)
    check("cambio: caja ligada al reclamo", movement.reference_id == claim["id"])
    row_a = db.get(Device, dev_a["id"])
    row_b = db.get(Device, dev_b["id"])
    check("cambio: recibido vuelve a inventario y queda pendiente",
          row_a.status == "en_stock" and row_a.repair_pending is True)
    check("cambio: entregado queda vendido", row_b.status == "vendido" and row_b.repair_pending is False)
    expect_error(
        "cambio: un reclamo cerrado no se vuelve a cambiar",
        lambda: warranty_service.exchange_device(db, SUPER, claim["id"], {"replacement_device_id": dev_c["id"]}),
        409,
    )

    claim2 = receive(dev_d["id"], "Batería inflada")
    zero = warranty_service.exchange_device(db, SUPER, claim2["id"], {"replacement_device_id": dev_c["id"]})
    check("cambio: sin diferencia no pide pago", float(zero["difference"]) == 0)
    check("cambio: sin diferencia no mueve caja", zero["cash_movement_id"] is None)
    cash_after = db.execute(
        select(CashMovement).where(CashMovement.reference_type == "warranty_claim")
    ).scalars().all()
    check("cambio: un solo movimiento de caja en total", len(cash_after) == len(cash_before) + 1)

    # ---------------------------------------------------------------- estados
    claim3 = receive(dev_f["id"], "Puerto de carga dañado")
    expect_error(
        "estado: 'cambiado' se registra con el cambio",
        lambda: warranty_service.change_status(db, SUPER, claim3["id"], {"status": "cambiado"}),
        409,
    )
    st = warranty_service.change_status(db, SUPER, claim3["id"], {"status": "en_reparacion"})
    check("estado: en reparación mantiene la marca pendiente",
          st["status"] == "en_reparacion" and db.get(Device, dev_f["id"]).repair_pending is True)
    st = warranty_service.change_status(db, SUPER, claim3["id"], {"status": "lista"})
    check("estado: listo limpia la reparación pendiente",
          st["status"] == "lista" and db.get(Device, dev_f["id"]).repair_pending is False)
    st = warranty_service.change_status(db, SUPER, claim3["id"], {"status": "entregado"})
    row_f = db.get(Device, dev_f["id"])
    check("estado: entregado cierra el reclamo",
          st["status"] == "entregado" and st["outcome"] == "reparado" and st["closed_at"] is not None)
    check("estado: entregado devuelve el equipo como vendido",
          row_f.status == "vendido" and row_f.repair_pending is False)

    # -------------------------------------------------------------- anulación
    claim4 = receive(dev_f["id"], "Revisión general")
    expect_error("anular: exige motivo",
                 lambda: warranty_service.cancel_claim(db, SUPER, claim4["id"], {}), 422)
    void = warranty_service.cancel_claim(db, SUPER, claim4["id"], {"reason": "El cliente desistió"})
    row_f = db.get(Device, dev_f["id"])
    check("anular: cierra con salida anulado", void["status"] == "anulado" and void["outcome"] == "anulado")
    check("anular: el equipo vuelve a vendido", row_f.status == "vendido" and row_f.repair_pending is False)
    check("anular: conserva el motivo en las notas", "El cliente desistió" in (void["notes"] or ""))

    # --------------------------------------------------------- fuera de vigencia
    age(db, sale_e["id"], 400)
    expired = warranty_service.lookup(db, SUPER, code=dev_e["imei"])
    check("vencida: detecta fuera de vigencia",
          expired["in_warranty"] is False and "venció" in (expired["reason"] or ""))
    expect_error("vencida: sin allow_expired se rechaza", lambda: receive(dev_e["id"], "Se apaga solo"), 409)
    expect_error(
        "vencida: el vendedor no puede forzarla",
        lambda: warranty_service.create_claim(
            db, SELLER,
            {"device_id": dev_e["id"], "reported_fault": "Se apaga solo",
             "customer_name": "Cliente QA", "allow_expired": True},
        ),
        409,
    )
    forced = warranty_service.create_claim(
        db, SUPER,
        {"device_id": dev_e["id"], "reported_fault": "Se apaga solo",
         "customer_name": "Cliente QA", "allow_expired": True},
    )
    check("vencida: el administrador la recibe con allow_expired", forced["status"] == "recibida")

    # ------------------------------------------------------------- listados
    claim_g = warranty_service.create_claim(
        db, SELLER, {"device_id": dev_g["id"], "reported_fault": "Se reinicia solo"},
    )
    check("alta: el vendedor registra y hereda el cliente de la venta",
          claim_g["status"] == "recibida" and claim_g["customer_name"] == "Cliente QA")
    rows = warranty_service.list_claims(db, SUPER, store_id=store.id, status="abiertos")
    check("listado: el filtro abiertos solo devuelve reclamos vigentes",
          all(row["status"] in warranty_service.OPEN_STATUSES for row in rows))
    search = warranty_service.list_claims(db, SUPER, store_id=store.id, search=dev_e["imei"])
    check("listado: búsqueda por IMEI", any(row["id"] == forced["id"] for row in search))
    summary = warranty_service.get_summary(db, SUPER, store_id=store.id)
    check("resumen: totaliza los reclamos del escenario", summary["claim_count"] == 6)
    check("resumen: dos reclamos quedan abiertos", summary["open_count"] == 2)
    check("resumen: suma lo cobrado en cambios", float(summary["difference_charged"]) == 300_000)

    ticket = warranty_service.get_ticket_payload(db, SELLER, claim["id"])
    check("ticket: disponible para el vendedor",
          ticket["claim"]["claim_number"] == claim["claim_number"] and ticket["ticket_width_mm"] in (58, 80))
    rendered = _app.test_client().get("/garantias")
    check("pagina: /garantias responde", rendered.status_code in (200, 302))
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
