"""Verificación del cierre aparte de los equipos vendidos con deuda pendiente.

Cubre: el equipo con deuda queda fuera del cuadre de caja del día, aparece en su
propia pestaña de cierre, cambia de estado al definir la deuda y abonar, el cierre
se guarda (y actualiza) en debt_closings y el detalle del reporte lo marca pendiente.

Rollback total: nada se persiste.
"""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import Category, DebtClosing, Sale, Store, User
from services import (
    cash_service,
    debt_closing_service,
    debt_service,
    inventory_service,
    report_service,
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
    body = "9913" + str(index).zfill(10)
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


def new_device(store, category, price, **extra):
    global INDEX
    INDEX += 1
    return inventory_service.create_device(
        db,
        SUPER,
        {
            "store_id": store.id,
            "category_id": category.id,
            "brand": "Monster QA",
            "model": "Cierre Deuda " + str(INDEX),
            "imei": imei_for(INDEX),
            "purchase_price": 1,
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
    phone_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "phone":
            phone_cat = cat
            break
    if SUPER is None or store is None or phone_cat is None:
        raise SystemExit("Faltan datos base (superadministrador, tienda o categoría teléfono).")

    buyer = {
        "document_type": "CC",
        "document_number": "991300001",
        "first_name": "Cliente",
        "last_name": "Cierre",
    }

    try:
        cash_service.open_cash(db, SUPER, {"store_id": store.id, "opening_amount": 0})
    except ApiError as exc:
        check("caja del día ya abierta o habilitada", exc.status_code == 409)

    before = cash_service.get_current(db, SUPER, store.id)

    # ------------------------------------------- venta de equipo con deuda
    device = new_device(store, phone_cat, 1200000, debt_pending=True)
    sale = sales_service.create_sale(
        db,
        SUPER,
        {
            "store_id": store.id,
            "payment_method": "efectivo",
            "talonario_number": "QA-CIERRE-1",
            "person": buyer,
            "items": [{"type": "device", "device_id": device["id"], "quantity": 1}],
        },
    )
    check("la venta registra el pendiente", money(sale["debt_pending_total"]) == 1200000.0)
    check("la venta factura el precio del equipo", money(sale["total"]) == 1200000.0)

    after = cash_service.get_current(db, SUPER, store.id)
    check(
        "el pendiente no suma al efectivo esperado del día",
        money(after["totals"]["expected_cash"]) == money(before["totals"]["expected_cash"]),
    )
    check(
        "el total cobrado de caja no cambia",
        money(after["sales"]["total"]) == money(before["sales"]["total"]),
    )
    check(
        "caja informa lo pendiente por deuda",
        money(after["sales"]["debt_pending_total"] - before["sales"]["debt_pending_total"])
        == 1200000.0,
    )

    # ---------------------------------------------------------- cierre del día
    summary = debt_closing_service.get_closing(db, SUPER, store_id=store.id)
    check("el cierre es por tienda", summary["store_id"] == store.id)
    check("el equipo con deuda aparece en el cierre", len(summary["items"]) >= 1)
    row = next(i for i in summary["items"] if i["device"]["id"] == device["id"])
    check("muestra el cliente de la venta", row["customer"]["name"] == "Cliente Cierre")
    check("muestra el talonario", row["talonario_number"] == "QA-CIERRE-1")
    check("el valor pendiente es el de la línea", money(row["pending_value"]) == 1200000.0)
    check("sin deuda definida aún", row["state"] == "sin_deuda")
    check("etiqueta legible", row["state_label"] == "Deuda por definir")
    check("suma lo pendiente del día", money(summary["calculated"]["total_amount"]) >= 1200000.0)
    check("aún no hay abonos", money(summary["calculated"]["paid_amount"]) == 0.0)
    check("no hay cierre guardado", summary["closing"] is None)
    check("cuenta los equipos sin deuda definida", summary["devices_without_debt"] >= 1)

    items = debt_closing_service.list_day_items(db, SUPER, store_id=store.id)
    check("list_day_items coincide", any(i["sale_item_id"] == row["sale_item_id"] for i in items))

    # ---------------------------------------------------- definir la deuda
    debt = debt_service.define_device_debt(
        db,
        SUPER,
        device["id"],
        {"purchase_price": 900000, "debt_amount": 900000, "creditor_name": "Proveedor QA"},
    )
    summary = debt_closing_service.get_closing(db, SUPER, store_id=store.id)
    row = next(i for i in summary["items"] if i["device"]["id"] == device["id"])
    check("la deuda queda ligada al equipo", money(row["debt"]["total_amount"]) == 900000.0)
    check("estado pasa a pendiente", row["state"] == "pendiente")
    check("etiqueta de pendiente", row["state_label"] == "Deuda definida por pagar")
    check("deuda sin abonar sigue pendiente", money(row["debt"]["balance"]) == 900000.0)
    check("el cierre cuenta el equipo con deuda", summary["devices_with_debt"] >= 1)

    # ------------------------------------------------------------- abonos
    debt_service.register_payment(
        db, SUPER, int(debt["id"]), {"amount": 400000, "payment_method": "transferencia"}
    )
    summary = debt_closing_service.get_closing(db, SUPER, store_id=store.id)
    row = next(i for i in summary["items"] if i["device"]["id"] == device["id"])
    check("abono parcial sigue pendiente", row["state"] == "pendiente")
    check(
        "el abono entra al cuadre del cierre",
        money(summary["calculated"]["paid_amount"]) == 400000.0,
    )

    debt_service.register_payment(
        db, SUPER, int(debt["id"]), {"amount": 500000, "payment_method": "transferencia"}
    )
    summary = debt_closing_service.get_closing(db, SUPER, store_id=store.id)
    row = next(i for i in summary["items"] if i["device"]["id"] == device["id"])
    check("deuda pagada del equipo", row["state"] == "pagada")
    check("etiqueta de pagada", row["state_label"] == "Pagada")
    check("saldo en cero", money(row["debt"]["balance"]) == 0.0)
    check("todo el cierre cuadra", money(summary["calculated"]["paid_amount"]) == 900000.0)

    # ------------------------------------------- acumulado multi-día (§8.19)
    sale_row = db.scalars(select(Sale).where(Sale.id == row["sale_id"])).first()
    original_created = sale_row.created_at
    sale_row.created_at = sale_row.created_at - timedelta(days=5)
    db.flush()
    summary = debt_closing_service.get_closing(db, SUPER, store_id=store.id)
    aged = next(i for i in summary["items"] if i["device"]["id"] == device["id"])
    check("arrastre: la venta de hace 5 días sigue en el cuadre de hoy",
          aged["sale_item_id"] == row["sale_item_id"])
    check("arrastre: dice cuántos días lleva pendiente", aged["days_open"] == 5)
    check("arrastre: informa la fecha de la venta",
          aged["sold_date"] == (
              date.fromisoformat(summary["business_date"]) - timedelta(days=5)
          ).isoformat())
    check("el acumulado dice desde cuándo arrastra",
          summary["first_sold_date"]
          == min(item["sold_date"] for item in summary["items"]))
    check("el cuadre se anuncia como acumulado", summary["accumulated"] is True)
    check("los estados se cuentan por separado",
          summary["counts"]["pagada"] >= 1 and summary["counts"]["sin_deuda"] >= 0)
    check("informa el saldo real con el proveedor",
          money(summary["calculated"]["supplier_balance"]) == 0.0)

    today = summary["business_date"]
    limited = debt_closing_service.get_closing(
        db, SUPER, store_id=store.id, from_date=today
    )
    check("ventana: desde hoy excluye la venta de hace 5 días",
          limited["from_date"] == today
          and all(i["device"]["id"] != device["id"] for i in limited["items"]))
    expect_error("ventana: rechaza una fecha inicial inválida",
                 lambda: debt_closing_service.get_closing(
                     db, SUPER, store_id=store.id, from_date="2026-13-99"),
                 400)

    sale_row.created_at = original_created
    db.flush()

    # -------------------------------------------------------- guardar cierre
    total_day = money(summary["calculated"]["total_amount"])
    closed = debt_closing_service.close_day(
        db,
        SUPER,
        {
            "store_id": store.id,
            "business_date": summary["business_date"],
            "notes": "Cierre QA",
            "status": "cuadrada",
        },
    )
    check("el cierre guarda el total", money(closed["closing"]["total_amount"]) == total_day)
    check("el cierre guarda lo pagado", money(closed["closing"]["paid_amount"]) == 900000.0)
    check(
        "el cierre guarda lo pendiente",
        money(closed["closing"]["pending_amount"]) == money(total_day - 900000.0),
    )
    check("el cierre queda cuadrado", closed["closing"]["status"] == "cuadrada")
    check("el cierre guarda notas", closed["closing"]["notes"] == "Cierre QA")
    check("el cierre indica quién lo hizo", closed["closing"]["closed_by"] is not None)

    stored = db.scalars(
        select(DebtClosing).where(
            DebtClosing.store_id == store.id,
            DebtClosing.business_date == summary["business_date"],
        )
    ).all()
    check("una sola fila por tienda y día", len(stored) == 1)
    check("la fila persiste el estado", stored[0].status == "cuadrada")

    again = debt_closing_service.get_closing(db, SUPER, store_id=store.id)
    check("el cierre guardado se devuelve", again["closing"] is not None)
    check("el cierre guardado coincide", money(again["closing"]["total_amount"]) == total_day)

    debt_closing_service.close_day(
        db,
        SUPER,
        {"store_id": store.id, "business_date": summary["business_date"], "status": "abierta"},
    )
    stored = db.scalars(
        select(DebtClosing).where(
            DebtClosing.store_id == store.id,
            DebtClosing.business_date == summary["business_date"],
        )
    ).all()
    check("re-cerrar actualiza la misma fila", len(stored) == 1)
    check("re-cerrar cambia el estado", stored[0].status == "abierta")

    history = debt_closing_service.list_closings(db, SUPER, store_id=store.id)
    check("el historial lista el cierre", any(c["business_date"] == summary["business_date"] for c in history))

    # ------------------------------------------------- detalle del reporte
    detail = report_service.sales_report(
        db,
        SUPER,
        store_id=store.id,
        group_by="item",
        date_from=summary["business_date"],
        date_to=summary["business_date"],
    )
    line = next(r for r in detail["rows"] if r["receipt_number"] == sale["receipt_number"])
    check("el detalle marca el equipo como pendiente", line["state"] == "Pendiente (deuda)")
    check("el detalle muestra el valor pendiente", money(line["total"]) == 1200000.0)
    check("el detalle no le asigna método de pago", line["payment_label"] == "")

    # --------------------------------------------------------- validaciones
    expect_error(
        "exige tienda para cerrar",
        lambda: debt_closing_service.close_day(db, SUPER, {"business_date": summary["business_date"]}),
        422,
    )
    expect_error(
        "rechaza una fecha inválida",
        lambda: debt_closing_service.get_closing(db, SUPER, store_id=store.id, business_date="2026-13-99"),
        400,
    )
    expect_error(
        "rechaza un estado inválido",
        lambda: debt_closing_service.close_day(
            db, SUPER, {"store_id": store.id, "status": "cerrada"}
        ),
        422,
    )
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
