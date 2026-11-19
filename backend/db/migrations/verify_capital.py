"""Verificación del plante (capital de trabajo) por tipo de capital.

Cubre: base por tienda y tipo, ventas de equipos y accesorios, obsequios
(desuento del plante de equipos y traspaso al de accesorios), equipos con
deuda (no entran al plante), cobros y costos de arreglos, ajustes manuales,
gastos personales y el aislamiento por tienda.

Rollback total: nada se persiste.
"""

from datetime import timedelta
from decimal import Decimal

from flask import render_template
from sqlalchemy import func, select

from app import create_app
from database import get_session_factory
from models import (
    CatalogProduct,
    Category,
    RepairType,
    StockLevel,
    Store,
    StoreCapital,
    Technician,
    User,
)
from services import (
    capital_service,
    cash_service,
    inventory_service,
    maintenance_service,
    sales_service,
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


def money(value):
    return round(float(value or 0), 2)


def imei_for(index):
    body = "9922" + str(index).zfill(10)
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


def new_device(store, category, cost, price, **extra):
    global INDEX
    INDEX += 1
    return inventory_service.create_device(
        db,
        SUPER,
        {
            "store_id": store.id,
            "category_id": category.id,
            "brand": "Monster QA",
            "model": "Plante " + str(INDEX),
            "imei": imei_for(INDEX),
            "purchase_price": cost,
            "sale_price": price,
            "condition": "nuevo",
            **extra,
        },
    )


try:
    SUPER = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(
        select(Store).where(Store.deleted_at.is_(None)).order_by(Store.id)
    ).first()
    other = db.scalars(
        select(Store).where(Store.deleted_at.is_(None), Store.id != store.id).order_by(Store.id)
    ).first()

    phone_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "phone":
            phone_cat = cat
            break
    accessory = db.execute(
        select(StockLevel, CatalogProduct)
        .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
        .where(
            StockLevel.store_id == store.id,
            StockLevel.quantity >= 4,
            CatalogProduct.deleted_at.is_(None),
            CatalogProduct.suggested_price > 0,
        )
        .order_by(StockLevel.quantity.desc())
    ).first()
    technician = db.scalars(
        select(Technician).where(
            Technician.store_id == store.id, Technician.is_active.is_(True)
        )
    ).first()
    repair_type = db.scalars(
        select(RepairType).where(RepairType.is_active.is_(True))
    ).first()

    if (
        SUPER is None
        or store is None
        or phone_cat is None
        or accessory is None
        or technician is None
        or repair_type is None
    ):
        raise SystemExit("Faltan datos base para verificar el plante.")

    _, product = accessory
    product_price = Decimal(str(product.suggested_price or 0))
    quantity_price = int((product.suggested_price or 0))

    try:
        cash_service.open_cash(db, SUPER, {"store_id": store.id, "opening_amount": 0})
    except ApiError as exc:
        check("caja del día ya abierta o habilitada", exc.status_code == 409)

    equipos = capital_service.fix_base(
        db, SUPER, {"store_id": store.id, "capital_type": "equipos", "base_amount": 1000000}
    )
    accesorios = capital_service.fix_base(
        db, SUPER, {"store_id": store.id, "capital_type": "accesorios", "base_amount": 200000}
    )
    check("base de equipos fijada", money(equipos["base_amount"]) == 1000000.0)
    check("base de accesorios fijada", money(accesorios["base_amount"]) == 200000.0)
    # En producción cada petición es su propia transacción; aquí todo corre en la
    # misma, así que now() del INSERT es anterior al fixed_at puesto en Python.
    # Se retrasa la base para simular el plante fijado en una jornada previa.
    _past = db.execute(select(func.now())).scalar_one() - timedelta(minutes=5)
    for _capital in db.scalars(select(StoreCapital)):
        _capital.fixed_at = _past
    db.flush()
    check(
        "una base por tienda y tipo",
        db.scalar(
            select(func.count())
            .select_from(StoreCapital)
            .where(
                StoreCapital.store_id == store.id,
                StoreCapital.deleted_at.is_(None),
            )
        )
        == 2,
    )

    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("capital adicional equipos fijado", money(pos["admin_capital"]) == 1000000.0)
    check("costo inventario equipos en stock presente", pos["inventory_cost"] >= 0)
    check("total plante equipos suma costo + admin", money(pos["total_plante"]) == money(pos["inventory_cost"] + pos["admin_capital"]))
    pos_acc = capital_service.position(db, SUPER, store_id=store.id, capital_type="accesorios")
    check("capital adicional accesorios fijado", money(pos_acc["admin_capital"]) == 200000.0)
    check("costo inventario accesorios en stock presente", pos_acc["inventory_cost"] >= 0)
    check("total plante accesorios suma costo + admin", money(pos_acc["total_plante"]) == money(pos_acc["inventory_cost"] + pos_acc["admin_capital"]))

    # ------------------------------------------------------------------ venta
    buyer = {
        "document_type": "CC",
        "document_number": "993300001",
        "first_name": "Cliente",
        "last_name": "Plante",
    }
    device = new_device(store, phone_cat, 500000, 700000)
    sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": store.id,
            "payment_method": "efectivo",
            "talonario_number": "QA-PLANTE-1",
            "person": buyer,
            "items": [
                {"type": "device", "device_id": device["id"], "quantity": 1},
                {
                    "type": "product",
                    "catalog_product_id": product.id,
                    "quantity": 1,
                    "is_gift": True,
                },
            ],
        },
    )
    gift_value = Decimal(str(sale["gift_total"] or 0))
    expected_device = Decimal("700000") - gift_value
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check(
        "venta de equipo registrada con obsequio",
        money(pos["movements"]["gift_discount"]) == money(gift_value),
    )
    pos_acc = capital_service.position(db, SUPER, store_id=store.id, capital_type="accesorios")
    check("obsequio registrado como pendiente en accesorios", money(pos_acc["pending_gift_reimbursement"]) >= money(gift_value))

    # ------------------------------------------------- venta con deuda pendiente
    debt_device = new_device(store, phone_cat, 1, 600000, debt_pending=True)
    sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": store.id,
            "payment_method": "efectivo",
            "talonario_number": "QA-PLANTE-2",
            "person": buyer,
            "items": [{"type": "device", "device_id": debt_device["id"], "quantity": 1}],
        },
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check(
        "equipo con deuda no entra al plante",
        money(pos["movements"]["sales"]) == money(expected_device),
    )

    # ------------------------------------------------------- venta de accesorio
    sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": store.id,
            "payment_method": "efectivo",
            "items": [
                {"type": "product", "catalog_product_id": product.id, "quantity": 2},
            ],
        },
    )
    pos_acc = capital_service.position(db, SUPER, store_id=store.id, capital_type="accesorios")
    check(
        "venta de accesorios suma al plante de accesorios",
        money(pos_acc["movements"]["sales"]) == money(product_price * 2),
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check(
        "venta de accesorios no toca el plante de equipos",
        money(pos["movements"]["sales"]) == money(expected_device),
    )

    # ------------------------------------------------------------ ajuste manual
    movement = capital_service.create_movement(
        db,
        SUPER,
        {
            "store_id": store.id,
            "capital_type": "equipos",
            "movement_type": "ingreso",
            "concept": "Sobrante de efectivo",
            "amount": 50000,
        },
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("efectivo adicional sube el plante", money(pos["movements"]["manual_income"]) == 50000.0)
    capital_service.delete_movement(db, SUPER, movement["id"])
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("eliminar el ajuste devuelve el plante", money(pos["movements"]["manual_income"]) == 0.0)

    # ------------------------------------------------------ arreglo de afuera
    external = maintenance_service.create_maintenance(
        db,
        SUPER,
        {
            "store_id": store.id,
            "is_external": True,
            "technician_id": technician.id,
            "repair_type_id": repair_type.id,
            "customer_name": "Cliente QA Plante",
            "customer_phone": "3001112233",
            "external_brand": "Samsung",
            "external_model": "A54",
            "external_serial": imei_for(900),
            "customer_charge": 120000,
            "payment_method": "efectivo",
            "comment": "Cambio de pantalla",
        },
    )
    maintenance_service.return_maintenance(
        db, SUPER, external["id"], {"cost": 80000, "customer_charge": 120000}
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("cobro de arreglo externo suma al plante", money(pos["movements"]["repairs_charged"]) == 120000.0)
    check("costo del arreglo se resta del plante", money(pos["movements"]["repair_costs"]) == 80000.0)

    # ----------------------------------------------------- arreglo de inventario
    stock_device = new_device(store, phone_cat, 300000, 450000)
    internal = maintenance_service.create_maintenance(
        db,
        SUPER,
        {
            "store_id": store.id,
            "device_id": stock_device["id"],
            "technician_id": technician.id,
            "repair_type_id": repair_type.id,
        },
    )
    maintenance_service.return_maintenance(db, SUPER, internal["id"], {"cost": 30000})
    refreshed = inventory_service.get_device(db, SUPER, stock_device["id"])
    check(
        "costo del arreglo se suma al costo del equipo",
        money(refreshed["purchase_price"]) == 330000.0,
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check(
        "costo de arreglo interno también se resta del plante",
        money(pos["movements"]["repair_costs"]) == 110000.0,
    )
    check(
        "arreglo interno no cobra al cliente",
        money(pos["movements"]["repairs_charged"]) == 120000.0,
    )

    # --------------------------------------------------- factura imprimible
    invoice = maintenance_service.get_invoice_payload(db, SUPER, external["id"])
    html = render_template("maintenance_invoice.html", **invoice)
    check("factura del arreglo incluye el cliente", "Cliente QA Plante" in html)
    check("factura del arreglo incluye el IMEI externo", imei_for(900) in html)
    check("factura del arreglo muestra el cobro", "$ 120.000" in html)
    internal_invoice = maintenance_service.get_invoice_payload(db, SUPER, internal["id"])
    check(
        "factura de arreglo interno cobra el costo al inventario",
        money(internal_invoice["total"]) == 30000.0,
    )

    # ------------------------------------------------------------ gasto personal
    vendedor = db.scalars(
        select(User).where(
            User.role == "vendedor",
            User.store_id == store.id,
            User.deleted_at.is_(None),
        )
    ).first()
    if vendedor is None:
        vendedor = User(
            email="verify.plante.vendedor@monster.test",
            full_name="Vendedor QA Plante",
            password_hash="x",
            role="vendedor",
            store_id=store.id,
            is_active=True,
        )
        db.add(vendedor)
        db.flush()
    expect_error(
        "gasto personal bloqueado sin habilitar",
        lambda: capital_service.create_personal_expense(
            db,
            vendedor,
            {"store_id": store.id, "description": "Pago de arriendo", "amount": 25000},
        ),
        403,
    )
    vendedor.can_personal_expenses = True
    db.flush()
    expense = capital_service.create_personal_expense(
        db,
        vendedor,
        {
            "store_id": store.id,
            "description": "Pago de arriendo",
            "observation": "Se descuenta del plante de equipos",
            "amount": 25000,
            "affects_plante": True,
            "capital_type": "equipos",
        },
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("gasto personal habilitado", money(expense["amount"]) == 25000.0)
    check("gasto que afecta el plante lo descuenta", money(pos["movements"]["personal"]) == 25000.0)
    capital_service.create_personal_expense(
        db,
        vendedor,
        {
            "store_id": store.id,
            "description": "Gasto sin efecto",
            "amount": 10000,
            "affects_plante": False,
        },
    )
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("gasto marcado sin efecto no descuenta", money(pos["movements"]["personal"]) == 25000.0)

    # ---------------------------------------------------------------- totales
    pos = capital_service.position(db, SUPER, store_id=store.id)
    check("plante final de equipos cuadra", money(pos["net_plante"]) == money(pos["admin_capital"]))
    check("base señalada como fijada", pos["fixed"] is True)
    check("total plante suma costo en stock más capital admin", money(pos["total_plante"]) == money(pos["inventory_cost"] + pos["admin_capital"]))

    # ------------------------------------------------------ aislamiento tienda
    if other is not None:
        admin = db.scalars(
            select(User).where(
                User.role == "administrador",
                User.store_id == other.id,
                User.deleted_at.is_(None),
            )
        ).first()
        if admin is None:
            admin = User(
                email="verify.plante.other@monster.test",
                full_name="Admin otra tienda",
                password_hash="x",
                role="administrador",
                store_id=other.id,
                is_active=True,
            )
            db.add(admin)
            db.flush()
        expect_error(
            "administrador no fija plante de otra tienda",
            lambda: capital_service.fix_base(
                db, admin, {"store_id": store.id, "base_amount": 10}
            ),
            403,
        )
        global_store = capital_service.position(db, admin)
        check("administrador solo ve su tienda", global_store["stores"] == 1)
        check(
            "su plante está sin fijar",
            global_store["fixed"] is False and global_store["current"] is None,
        )

    # ------------------------------------------------------------- multi-tienda
    wide = capital_service.position(db, SUPER)
    if other is None:
        check("superadmin ve la unica tienda", wide["stores"] == 1)
        check(
            "una tienda fijada no es estado parcial",
            wide["partial"] is False and wide["fixed"] is True,
        )
    else:
        check("superadmin recorre todas las tiendas", wide["stores"] >= 2)
        check("estado parcial", wide["partial"] is True and wide["fixed"] is False)
    check("tiendas con plante fijado", wide["stores_with_plante"] == 1)
    check("base agregada solo de la tienda fijada", money(wide["base"]) == 1000000.0)

    # ------------------------------------------------------------- validaciones
    expect_error(
        "tipo de plante inválido",
        lambda: capital_service.position(db, SUPER, capital_type="maquinaria"),
        422,
    )
    expect_error(
        "base sin monto",
        lambda: capital_service.fix_base(db, SUPER, {"store_id": store.id}),
        422,
    )
    expect_error(
        "movimiento manual sin monto",
        lambda: capital_service.create_movement(
            db,
            SUPER,
            {
                "store_id": store.id,
                "movement_type": "ingreso",
                "concept": "Sin valor",
                "amount": 0,
            },
        ),
        422,
    )
    list_view = capital_service.list_movements(db, SUPER, store_id=store.id)
    check("listado de movimientos del plante", isinstance(list_view, list))
    check(
        "gastos personales visibles para el admin",
        len(capital_service.list_personal_expenses(db, SUPER, store_id=store.id)) >= 2,
    )
    check(
        "vendedor solo ve sus gastos",
        len(
            capital_service.list_personal_expenses(
                db, vendedor, store_id=store.id, only_own=True
            )
        )
        == 2,
    )
except Exception as exc:  # noqa: BLE001
    import traceback

    traceback.print_exc()
    errors.append("unexpected: " + type(exc).__name__ + ": " + str(exc))
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
