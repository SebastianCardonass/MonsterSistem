"""Verificación del talonario, la posición de inventario, los obsequios, las
transferencias múltiples y la caja cerrada.

Cubre la columna sales.talonario_number (obligatoria solo con equipos
serializados, normalizada y buscable), el desglose de teléfonos en stock a
precio de compra separado entre plata propia y deuda, su saldo real por pagar,
el efectivo de caja y las cuentas por pagar. Rollback total.
"""

from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import func, select

from app import create_app
from database import get_session_factory
from models import Category, CashMovement, Store, User
from services import cash_service, debt_service, inventory_service, invoice_service, sales_service
from services.catalog_service import create_product
from services.device_identity import category_kind
from utils.errors import ApiError
from utils.permissions import get_permissions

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


def imei_for(index):
    body = "9912" + str(index).zfill(10)
    total = 0
    for position, digit in enumerate(reversed(body)):
        value = int(digit)
        if position % 2 == 0:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return body + str((10 - total % 10) % 10)


def caja_de_la_venta(sale_id):
    """Efectivo que la venta dejó en la caja del día."""
    return float(
        db.scalar(
            select(func.coalesce(func.sum(CashMovement.amount), 0)).where(
                CashMovement.reference_type == "sale",
                CashMovement.reference_id == sale_id,
                CashMovement.movement_type == "ingreso",
            )
        )
    )


_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()

try:
    SUPER = db.scalars(select(User).where(User.role == "superadministrador")).first()
    if SUPER is None:
        raise SystemExit("Falta un superadministrador base.")

    phone_cat = tablet_cat = supply_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        kind = category_kind(cat)
        if phone_cat is None and kind == "phone":
            phone_cat = cat
        if tablet_cat is None and kind == "tablet":
            tablet_cat = cat
        if supply_cat is None and cat.control_type == "por_cantidad":
            supply_cat = cat
    if phone_cat is None or supply_cat is None:
        raise SystemExit("Faltan categorías teléfono y por cantidad.")

    # Tienda propia para que las cuentas del panel sean deterministas.
    qa = Store(name="MONSTER QA Talonario", code="QAT", timezone="America/Bogota")
    db.add(qa)
    db.flush()

    ADMIN = SimpleNamespace(role="administrador", store_id=qa.id, id=SUPER.id)
    buyer = {
        "document_type": "CC",
        "document_number": "991200007",
        "first_name": "Cliente",
        "last_name": "Talonario",
    }

    def new_device(index, category, cost, price, **extra):
        return inventory_service.create_device(
            db,
            SUPER,
            {
                "store_id": qa.id,
                "category_id": category.id,
                "brand": "Monster QA",
                "model": "Talonario " + str(index),
                "imei": imei_for(index),
                "purchase_price": cost,
                "sale_price": price,
                "condition": "nuevo",
                **extra,
            },
        )

    dev_free = new_device(1, phone_cat, 1_000_000, 1_500_000)
    dev_undefined = new_device(2, phone_cat, 2_000_000, 2_600_000, debt_pending=True)
    dev_debted = new_device(3, phone_cat, 3_000_000, 3_900_000)
    if tablet_cat is not None:
        new_device(4, tablet_cat, 4_000_000, 5_000_000)

    debt = debt_service.create_debt(
        db,
        SUPER,
        {
            "device_id": dev_debted["id"],
            "creditor_name": "Proveedor QA",
            "total_amount": 3_000_000,
            "initial_payment": 1_500_000,
            "initial_payment_method": "transferencia",
        },
    )

    position = inventory_service.get_position(db, SUPER, store_id=qa.id)
    phones = position["phones"]
    check("posición: solo cuenta teléfonos en stock", phones["units"] == 3)
    check("posición: valor total a precio de compra", phones["cost"] == 4_000_001)
    check("posición: plata propia separada de la deuda",
          phones["paid_units"] == 1 and phones["paid_cost"] == 1_000_000)
    check("posición: teléfonos con deuda (definida y sin definir)",
          phones["debt_units"] == 2 and phones["debt_cost"] == 3_000_001)
    check("posición: el teléfono con deuda sin definir vale 1 hasta resolver la deuda",
          round(phones["cost"] - phones["paid_cost"] - phones["debt_cost"], 2) == 0
          and phones["debt_cost"] == 1 + 3_000_000)
    check("posición: saldo real por pagar de esos teléfonos",
          phones["debt_owed"] == 1_500_000)
    check("posición: uno sigue con deuda sin definir", phones["undefined_units"] == 1)
    check("posición: costo + deuda = total, sin mezclar",
          round(phones["paid_cost"] + phones["debt_cost"], 2) == phones["cost"])
    check("posición: cuentas por pagar de la tienda",
          position["debts"]["balance"] == 1_500_000
          and position["debts"]["active_count"] == 1)
    check("posición: caja sin abrir marca 0 efectivo",
          position["cash"]["available"] == 0 and position["cash"]["open_stores"] == 0)

    cash_service.open_cash(db, SUPER, {"store_id": qa.id, "opening_amount": 500_000})

    expect_error("talonario: bloquea la venta de un teléfono",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "efectivo", "person": buyer,
                      "items": [{"type": "device", "device_id": dev_free["id"]}]},
                 ), 422)

    sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": qa.id,
            "payment_method": "efectivo",
            "person": buyer,
            "talonario_number": "qa 12/3",
            "items": [{"type": "device", "device_id": dev_free["id"]}],
        },
    )
    check("talonario: obligatorio y guardado normalizado", sale["talonario_number"] == "QA12/3")
    check("talonario: el equipo vendido sale del inventario de teléfonos",
          inventory_service.get_position(db, SUPER, store_id=qa.id)["phones"]["units"] == 2)
    check("posición: el efectivo sube con apertura + venta",
          inventory_service.get_position(db, SUPER, store_id=qa.id)["cash"]["available"] == 2_000_000)

    expect_error("talonario: rechaza caracteres inválidos",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "efectivo", "person": buyer,
                      "talonario_number": "!!#mala",
                      "items": [{"type": "device", "device_id": dev_undefined["id"]}]},
                 ), 422)

    product = create_product(
        db,
        SUPER,
        {
            "category_id": supply_cat.id,
            "name": "Cargador QA Talonario",
            "sku": "QA-TAL-01",
            "barcode": "QA7700000000001",
            "suggested_price": 50_000,
            "cost": 30_000,
            "initial_stock": 5,
            "stock_store_id": qa.id,
        },
    )
    product_sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": qa.id,
            "payment_method": "efectivo",
            "items": [{"type": "product", "catalog_product_id": product["id"], "quantity": 2}],
        },
    )
    check("talonario: opcional en productos por cantidad",
          product_sale["talonario_number"] is None)

    ticket = sales_service.get_receipt_payload(db, SUPER, sale["id"])
    check("talonario: llega al ticket imprimible",
          ticket["sale"]["talonario_number"] == "QA12/3")

    pdf = invoice_service.build_sale_invoice(ticket)
    check("talonario: la factura PDF se genera con el talonario en la ficha",
          len(pdf) > 1000)
    no_talonario = sales_service.get_receipt_payload(db, SUPER, product_sale["id"])
    check("talonario: la factura de una venta sin talonario también se genera",
          len(invoice_service.build_sale_invoice(no_talonario)) > 1000)

    found = sales_service.list_sales(db, SUPER, store_id=qa.id, search="qa12")
    check("talonario: buscable en el historial", any(row["id"] == sale["id"] for row in found))

    all_stores = inventory_service.get_position(db, SUPER, store_id=None)
    expected = Decimal("0")
    active_stores = db.scalars(
        select(Store).where(Store.is_active.is_(True), Store.deleted_at.is_(None))
    ).all()
    for store in active_stores:
        snapshot = cash_service.get_current(db, SUPER, int(store.id))
        expected += Decimal(str(snapshot["totals"]["expected_cash"]))
    check("posición: todas las tiendas suma el efectivo de cada caja",
          abs(all_stores["cash"]["available"] - float(expected)) < 0.01
          and all_stores["cash"]["stores"] == len(active_stores))

    seller_permissions = get_permissions("vendedor")
    check("permisos: el vendedor no tiene acceso al panel de posición",
          "inventory" not in seller_permissions)
    check("permisos: admin y super sí lo tienen",
          "inventory" in get_permissions("administrador")
          and "inventory" in get_permissions("superadministrador"))

    fresh = inventory_service.get_position(db, SUPER, store_id=qa.id)
    masked = inventory_service.get_position(db, ADMIN, store_id=qa.id)
    check("permisos: el administrador ve la misma posición de su tienda",
          masked["phones"] == fresh["phones"]
          and masked["cash"] == fresh["cash"]
          and masked["debts"]["balance"] == fresh["debts"]["balance"])

    # ----------------------------------------------------------- 6. obsequios
    gift_product = create_product(
        db,
        SUPER,
        {
            "category_id": supply_cat.id,
            "name": "Funda QA Obsequio",
            "sku": "QA-GIFT-01",
            "barcode": "QA7700000000002",
            "suggested_price": 60_000,
            "cost": 20_000,
            "initial_stock": 10,
            "stock_store_id": qa.id,
        },
    )
    dev_gift = new_device(5, phone_cat, 800_000, 1_000_000)
    dev_small = new_device(6, phone_cat, 100_000, 200_000)

    gift_sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": qa.id,
            "payment_method": "efectivo",
            "person": buyer,
            "talonario_number": "QA-GIFT-1",
            "items": [
                {"type": "device", "device_id": dev_gift["id"]},
                {
                    "type": "product",
                    "catalog_product_id": gift_product["id"],
                    "quantity": 2,
                    "is_gift": True,
                },
            ],
        },
    )
    device_line = next(item for item in gift_sale["items"] if item["device_id"])
    gift_line = next(item for item in gift_sale["items"] if item["catalog_product_id"])
    check("obsequio: guarda el valor regalado en la línea",
          gift_line["is_gift"] and gift_line["gift_value"] == 120_000)
    check("obsequio: la línea del accesorio registra el valor del obsequio",
          gift_line["line_total"] == 120_000)
    check("obsequio: el valor del obsequio se descuenta del equipo",
          device_line["line_total"] == 880_000 and device_line["discount"] == 120_000)
    check("obsequio: el equipo no se rebaja en precio unitario",
          device_line["unit_price"] == 1_000_000)
    check("obsequio: a la persona se le sigue cobrando el valor del teléfono",
          gift_sale["subtotal"] == 1_000_000
          and gift_sale["discount"] == 0
          and gift_sale["total"] == 1_000_000
          and gift_sale["gift_total"] == 120_000)
    check("obsequio: el efectivo entra por el total neto de la venta",
          gift_sale["total"] == caja_de_la_venta(gift_sale["id"]))

    # Un descuento escrito en una línea no puede saltar a otra: el equipo lleva
    # el descuento y el accesorio regalado queda intacto.
    # Un descuento escrito en una línea no puede saltar a otra: el equipo lleva
    # el descuento y el accesorio regalado queda intacto.
    dev_gift2 = new_device(7, phone_cat, 800_000, 1_000_000)
    mixed_sale = sales_service.create_sale(
        db, SUPER,
        {"store_id": qa.id, "payment_method": "efectivo", "person": buyer,
         "talonario_number": "QA-GIFT-4",
         "items": [
             {"type": "device", "device_id": dev_gift2["id"], "discount": 150_000},
             {"type": "product", "catalog_product_id": gift_product["id"],
              "quantity": 1, "is_gift": True},
         ]},
    )
    mixed_device = next(i for i in mixed_sale["items"] if i["device_id"])
    mixed_gift = next(i for i in mixed_sale["items"] if i["catalog_product_id"])
    check("descuento: el equipo descuenta su propio descuento más el obsequio",
          mixed_device["discount"] == 210_000
          and mixed_device["line_total"] == 790_000)
    check("descuento: la línea regalada recibe el valor interno",
          mixed_gift["discount"] == 0
          and mixed_gift["line_total"] == 60_000
          and mixed_gift["gift_value"] == 60_000)
    check("descuento: el total es la suma de las líneas",
          mixed_sale["total"] == 850_000
          and mixed_sale["discount"] == 150_000
          and mixed_sale["gift_total"] == 60_000
          and mixed_sale["total"] == sum(i["line_total"] for i in mixed_sale["items"]))

    expect_error("obsequio: un equipo no puede regalarse",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "efectivo", "person": buyer,
                      "talonario_number": "QA-GIFT-2",
                      "items": [{"type": "device", "device_id": dev_small["id"],
                                 "is_gift": True}]},
                 ), 422)
    expect_error("obsequio: exige un equipo que absorba el valor",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "efectivo",
                      "items": [{"type": "product",
                                 "catalog_product_id": gift_product["id"],
                                 "quantity": 1, "is_gift": True}]},
                 ), 422)
    expect_error("obsequio: no puede superar el valor de los equipos",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "efectivo", "person": buyer,
                      "talonario_number": "QA-GIFT-3",
                      "items": [{"type": "device", "device_id": dev_small["id"]},
                                {"type": "product",
                                 "catalog_product_id": gift_product["id"],
                                 "quantity": 4, "is_gift": True}]},
                 ), 422)

    # -------------------------------------------------- 8. varias transferencias
    cash_before = cash_service.get_current(db, SUPER, qa.id)["totals"]["expected_cash"]

    transfer_sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": qa.id,
            "payment_method": "transferencia",
            "person": buyer,
            "talonario_number": "QA-TR-1",
            "items": [{"type": "device", "device_id": dev_small["id"]}],
            "payment_breakdown": {"transferencia_1": 120_000, "transferencia_2": 80_000},
        },
    )
    check("transferencias: conserva las dos claves",
          sorted(transfer_sale["payment_breakdown"]) == ["transferencia_1", "transferencia_2"])
    check("transferencias: la suma cuadra con el total",
          sum(transfer_sale["payment_breakdown"].values()) == transfer_sale["total"] == 200_000)
    check("transferencias: no mueven el efectivo de la caja",
          cash_service.get_current(db, SUPER, qa.id)["totals"]["expected_cash"] == cash_before)

    single_transfer = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": qa.id,
            "payment_method": "transferencia",
            "items": [{"type": "product", "catalog_product_id": gift_product["id"],
                       "quantity": 1}],
            "payment_breakdown": {"transferencia": 60_000},
        },
    )
    check("transferencias: una sola se guarda con la clave simple",
          single_transfer["payment_breakdown"] == {"transferencia": 60_000})

    expect_error("transferencias: el desglose debe coincidir con el total",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "transferencia",
                      "items": [{"type": "product",
                                 "catalog_product_id": gift_product["id"], "quantity": 1}],
                      "payment_breakdown": {"transferencia_1": 10_000}},
                 ), 422)

    mixed_sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": qa.id,
            "payment_method": "mixto",
            "items": [{"type": "product", "catalog_product_id": gift_product["id"],
                       "quantity": 3}],
            "payment_breakdown": {"efectivo": 100_000, "transferencia_1": 50_000,
                                  "transferencia_2": 30_000},
        },
    )
    check("transferencias: conviven con el efectivo en un pago mixto",
          mixed_sale["total"] == 180_000
          and cash_service.get_current(db, SUPER, qa.id)["totals"]["expected_cash"]
          == cash_before + 100_000)

    # ------------------------------------------------------- 10. caja cerrada
    cash_service.close_cash(
        db, SUPER, {"store_id": qa.id, "counted_cash": 0, "notes": "cierre QA"}
    )
    expect_error("caja cerrada: bloquea una venta nueva",
                 lambda: sales_service.create_sale(
                     db, SUPER,
                     {"store_id": qa.id, "payment_method": "efectivo",
                      "items": [{"type": "product",
                                 "catalog_product_id": gift_product["id"], "quantity": 1}]},
                 ), 409)

    rendered = _app.test_client().get("/inventario")
    check("página: /inventario responde", rendered.status_code in (200, 302))
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
