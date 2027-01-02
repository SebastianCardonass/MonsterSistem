"""Verificación de apartados, cobros en garantía, origen del costo de
mantenimiento y costo de compra pendiente. Rollback total: nada se persiste.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import (
    CashMovement, CatalogProduct, Category, Device, Layaway, RepairType, StockLevel, Store,
    Technician, User,
)
from services import (
    capital_service, cash_service, inventory_service, layaway_service, maintenance_service,
    report_service, sales_service, warranty_service,
)
from services.device_identity import category_kind
from utils.errors import ApiError

db = get_session_factory()()
errors = []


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


_app = create_app()
_app.test_request_context().push()


def imei_for(index):
    body = "9913" + str(index).zfill(10)
    total = 0
    for position, digit in enumerate(reversed(body)):
        value = int(digit)
        if position % 2 == 0:
            value = value * 2 - 9 if value * 2 > 9 else value * 2
        total += value
    return body + str((10 - total % 10) % 10)


def device(index, cost, price=1_000_000, **extra):
    return inventory_service.create_device(db, SUPER, {
        "store_id": store.id, "category_id": phone_cat.id, "brand": "Monster QA",
        "model": f"Apartado {index}", "imei": imei_for(index), "purchase_price": cost,
        "sale_price": price, "condition": "nuevo", **extra,
    })


def plante():
    db.flush()
    p = capital_service.position(db, SUPER, store_id=store.id, capital_type="equipos")
    return p


def cash():
    db.flush()
    return cash_service.get_current(db, SUPER, store.id)


def repair(dev, cost, **extra):
    order = maintenance_service.create_maintenance(db, SUPER, {
        "store_id": store.id, "device_id": dev["id"], "technician_id": tech.id,
        "repair_type_id": rt.id, "estimated_hours": 2,
    })
    return maintenance_service.return_maintenance(db, SUPER, order["id"], {"cost": cost, **extra})


def layaway(dev, **extra):
    return layaway_service.create_layaway(db, SUPER, {
        "store_id": store.id, "device_id": dev["id"], "person": BUYER, "agreed_price": 1_000_000,
        "deposit_amount": 200_000, "payment_method": "efectivo", **extra,
    })


def sale(items, **extra):
    return sales_service.create_sale(db, SUPER, {
        "store_id": store.id, "payment_method": "efectivo", "talonario_number": "QA-1",
        "person": BUYER, "items": items, **extra,
    })


def d(a, b, key):
    return round(a[key] - b[key], 2)


try:
    SUPER = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(select(Store).where(Store.deleted_at.is_(None), Store.is_active)).first()
    phone_cat = next(c for c in db.scalars(select(Category).where(Category.deleted_at.is_(None)))
                     if category_kind(c) == "phone")
    tech = db.scalars(select(Technician).where(Technician.deleted_at.is_(None))).first()
    rt = db.scalars(select(RepairType).where(RepairType.deleted_at.is_(None))).first()
    if tech is None:
        tech = Technician(name="QA", store_id=store.id)
        db.add(tech)
        db.flush()
    SELLER = SimpleNamespace(role="vendedor", store_id=store.id, id=SUPER.id)
    BUYER = {"document_type": "CC", "document_number": "991300002", "first_name": "Cliente",
             "last_name": "QA", "phone": "3000000000"}

    dev_closed = device(90, 100_000)
    today = cash_service._today(db, store)
    state = cash()
    if state["can_open"]:
        expect_error("caja cerrada: no deja apartar", lambda: layaway(dev_closed), 409)
        cash_service.open_cash(db, SUPER, {"store_id": store.id, "opening_amount": 500_000})
    elif state["can_reopen"]:
        cash_service.reopen_cash(db, SUPER, {"store_id": store.id, "reason": "Prueba QA"})
    capital_service.fix_base(db, SUPER, {"store_id": store.id, "capital_type": "equipos", "base_amount": 5_000_000})
    # now() es fijo en la transacción: la base queda justo antes de lo que se registra.
    capital_service.get_base(db, store.id, "equipos").fixed_at = datetime.now(timezone.utc) - timedelta(days=30)
    old = device(91, 400_000)
    row_old = db.get(Device, old["id"])
    row_old.created_at = datetime.now(timezone.utc) - timedelta(days=60)
    db.flush()

    # ------------------------------------------------------- mantenimiento
    for label, dev in (("equipo nuevo", device(1, 300_000)), ("equipo viejo", old),
                       ("sin gasto", device(2, 300_000, skip_expense=True))):
        p0, c0 = plante(), cash()
        order = repair(dev, 50_000, cost_source="plante")
        p1, c1 = plante(), cash()
        check(f"mantenimiento por plante, {label}: baja 50.000 una sola vez", d(p1, p0, "admin_capital") == -50_000, d(p1, p0, "admin_capital"))
        check(f"mantenimiento por plante, {label}: el costo sube", d(p1, p0, "inventory_cost") == 50_000)
        check(f"mantenimiento por plante, {label}: no toca caja", c1["totals"]["expected_cash"] == c0["totals"]["expected_cash"])
        order = repair(dev, 30_000, cost_source="caja")
        p2, c2 = plante(), cash()
        check(f"mantenimiento por caja, {label}: no toca plante", d(p2, p1, "admin_capital") == 0, d(p2, p1, "admin_capital"))
        check(f"mantenimiento por caja, {label}: sale de caja", c2["totals"]["expected_cash"] - c1["totals"]["expected_cash"] == -30_000)
        check(f"mantenimiento, {label}: costo del equipo suma ambos", float(db.get(Device, dev["id"]).purchase_price) in (380_000.0, 480_000.0))
    check("orden guarda el origen", order["cost_source"] == "caja")
    expect_error("origen inválido", lambda: repair(device(3, 1000), 10, cost_source="otro"), 422)
    db.expire_all()

    # ------------------------------------------------------ costo pendiente
    p0 = plante()
    pend = device(10, 777, cost_pending=True)
    check("pendiente: costo en 0 y marcado", pend["cost_pending"] and pend["purchase_price"] == 0)
    check("pendiente: no mueve el plante", d(plante(), p0, "total_plante") == 0)
    listed = inventory_service.list_devices(db, SUPER, store_id=store.id, cost_pending=True)
    check("pendiente: aparece en la lista", any(r["id"] == pend["id"] for r in listed) and all(r["cost_pending"] for r in listed))
    check("pendiente: el resumen lo cuenta", inventory_service.get_summary(db, SUPER, store_id=store.id)["cost_pending_devices"] == len(listed))
    check("pendiente: vendedor no ve costos", "purchase_price" not in inventory_service.list_devices(db, SELLER, store_id=store.id, cost_pending=True)[0])
    repair(pend, 20_000, cost_source="plante")
    sale([{"type": "device", "device_id": pend["id"]}])
    check("pendiente vendido: sigue en la lista", any(r["id"] == pend["id"] for r in inventory_service.list_devices(db, SUPER, store_id=store.id, cost_pending=True)))
    p1 = plante()
    done = inventory_service.set_pending_cost(db, SUPER, pend["id"], {"purchase_price": 600_000})
    check("pendiente: al definirlo conserva el arreglo", done["purchase_price"] == 620_000 and not done["cost_pending"])
    check("pendiente: ahora sí descuenta la compra", d(plante(), p1, "admin_capital") == -600_000, d(plante(), p1, "admin_capital"))
    expect_error("pendiente: no se define dos veces", lambda: inventory_service.set_pending_cost(db, SUPER, pend["id"], {"purchase_price": 1}), 409)
    expect_error("pendiente + deuda", lambda: device(11, 0, cost_pending=True, debt_pending=True), 422)
    free = device(12, 0, cost_pending=True, skip_expense=True)
    p2 = plante()
    inventory_service.update_device(db, SUPER, free["id"], {"purchase_price": 250_000})
    p3 = plante()
    check("pendiente sin gasto: suma al inventario y no descuenta", d(p3, p2, "inventory_cost") == 250_000 and d(p3, p2, "admin_capital") == 0)
    store.inventory_without_expense = True
    db.flush()
    p2 = plante()
    allowed = device(13, 0, cost_pending=True)
    inventory_service.set_pending_cost(db, SUPER, allowed["id"], {"purchase_price": 100_000})
    check("permiso por tienda + pendiente: no descuenta", d(plante(), p2, "admin_capital") == 0 and allowed["skip_expense"])
    store.inventory_without_expense = False
    edited = device(14, 0, cost_pending=True)
    inventory_service.update_device(db, SUPER, edited["id"], {"purchase_price": 0, "sale_price": 5})
    check("editar sin costo no quita la marca", db.get(Device, edited["id"]).cost_pending)

    # ----------------------------------------------------------- apartados
    a_dev = device(20, 500_000)
    p0, c0 = plante(), cash()
    ap = layaway(a_dev, trade_in_description="iPhone 11", trade_in_value=300_000)
    p1, c1 = plante(), cash()
    check("apartado: falta 500.000", ap["balance"] == 500_000)
    check("apartado: vence en 7 días", timedelta(days=6, hours=23) < datetime.fromisoformat(ap["expires_at"]) - datetime.now(timezone.utc) <= timedelta(days=7))
    check("apartado: abono entra a caja", c1["totals"]["expected_cash"] - c0["totals"]["expected_cash"] == 200_000)
    check("apartado: el equipo sigue en el plante", d(p1, p0, "total_plante") == 0)
    check("apartado: no muestra el costo", "purchase_price" not in ap["device"])
    expect_error("apartado: no se vende a otro", lambda: sale([{"type": "device", "device_id": a_dev["id"]}]), 409)
    expect_error("apartado: no se aparta dos veces", lambda: layaway(a_dev), 409)
    expect_error("apartado: no va a mantenimiento", lambda: repair(a_dev, 1), 409)
    small = device(21, 1)
    expect_error("apartado: abono mayor al precio", lambda: layaway(small, deposit_amount=2_000_000), 422)
    expect_error("apartado: equipo sin valor", lambda: layaway(small, trade_in_description="Algo"), 422)
    expect_error("apartado: sin cliente", lambda: layaway(small, person=None), 422)
    options = sales_service.get_sale_options(db, SUPER, store.id, kind="device", search=a_dev["imei"], page_size=10)
    check("apartado: no sale en ventas", not options["devices"])

    other = {**BUYER, "document_number": "991300003"}
    expect_error("entrega: exige el mismo cliente", lambda: sale([{"type": "device", "device_id": a_dev["id"]}], layaway_id=ap["id"], person=other), 422)
    trade = {"category_id": phone_cat.id, "imei": imei_for(22), "brand": "Apple", "model": "iPhone 11",
             "purchase_price": 300_000, "sale_price": 450_000}
    s = sale([{"type": "device", "device_id": a_dev["id"], "unit_price": 1_000_000}], layaway_id=ap["id"], trade_in=trade)
    c2 = cash()
    check("entrega: solo entra lo que faltaba", c2["totals"]["expected_cash"] - c1["totals"]["expected_cash"] == 500_000, c2["totals"]["expected_cash"] - c1["totals"]["expected_cash"])
    check("entrega: venta completa y abono aparte", s["total"] == 1_000_000 and s["deposit_total"] == 200_000)
    check("entrega: apartado completado", layaway_service.get_layaway(db, SUPER, ap["id"])["status"] == "completado")
    sm = c2["sales"]
    check("caja: el total cuadra con los medios", abs(sm["total"] - (sm["cash"] + sm["transfer"] + sm["card"] + sm["trade_in_total"] + sm["deposit_total"])) < 0.01)
    rep = {i["key"]: i["value"] for i in report_service.sales_report(db, SUPER, store_id=store.id, date_from=today.isoformat(), date_to=today.isoformat())["summary"]}
    check("reporte: muestra el abono y cuadra", rep["deposit_total"] >= 200_000 and abs(rep["total"] - rep["cash"] - rep["transfer"] - rep["card"] - rep["trade_in_total"] - rep["deposit_total"]) < 0.01)
    sales_service.cancel_sale(db, SUPER, s["id"], {"reason": "Prueba QA"})
    db.flush()
    check("anular la venta: el apartado se reactiva", layaway_service.get_layaway(db, SUPER, ap["id"])["status"] == "activo" and db.get(Device, a_dev["id"]).status == "apartado")
    check("anular la venta: caja vuelve al abono", cash()["totals"]["expected_cash"] == c1["totals"]["expected_cash"])

    # vencimiento
    db.get(Layaway, ap["id"]).expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.flush()
    expired = layaway_service.expire_due(db)
    mine = [x for x in expired if x["id"] == ap["id"]]
    check("vencido: libera el equipo y deja saldo", len(mine) == 1 and mine[0]["credit_balance"] == 200_000 and db.get(Device, a_dev["id"]).status == "en_stock")
    check("vencido: caja intacta, no se devuelve", cash()["totals"]["expected_cash"] == c1["totals"]["expected_cash"])
    check("vencido: no se repite", not layaway_service.expire_due(db))
    text = layaway_service._message(db, mine[0], "t", [])
    check("vencido: el aviso se arma", "AP-" in text and "Monster QA" in text)

    acc_cat = next(c for c in db.scalars(select(Category).where(Category.deleted_at.is_(None))) if c.control_type == "por_cantidad" and c.is_active)
    prod = CatalogProduct(sku="QA-AP-1", barcode="QAAP00001", name="Cargador QA", category_id=acc_cat.id, cost=10_000, suggested_price=50_000)
    db.add(prod)
    db.flush()
    db.add(StockLevel(store_id=store.id, catalog_product_id=prod.id, quantity=20, min_quantity=0))
    db.flush()
    expect_error("saldo: no sirve para equipos", lambda: sale([{"type": "device", "device_id": a_dev["id"]}], layaway_id=ap["id"]), 422)
    line = lambda q: [{"type": "product", "catalog_product_id": prod.id, "quantity": q}]
    c3 = cash()
    s1 = sale(line(3), layaway_id=ap["id"])
    check("saldo: cubre todo y no entra efectivo", s1["deposit_total"] == 150_000 and cash()["totals"]["expected_cash"] == c3["totals"]["expected_cash"])
    s2 = sale(line(2), layaway_id=ap["id"])
    check("saldo: usa lo que queda y cobra el resto", s2["deposit_total"] == 50_000 and cash()["totals"]["expected_cash"] - c3["totals"]["expected_cash"] == 50_000)
    expect_error("saldo: agotado", lambda: sale(line(1), layaway_id=ap["id"]), 409)
    sales_service.cancel_sale(db, SUPER, s1["id"], {"reason": "Prueba QA"})
    db.flush()
    check("saldo: se recupera al anular", layaway_service.get_layaway(db, SUPER, ap["id"])["credit_balance"] == 150_000)
    sm = layaway_service.list_layaways(db, SUPER, store_id=store.id, status="saldo", search=ap["number"])
    check("lista: busca por número y filtra saldo", [x["id"] for x in sm["items"]] == [ap["id"]] and sm["summary"]["credit_balance"] >= 150_000)

    c4 = cash()
    mixed = layaway(device(23, 1000), payment_method="mixto", payment_breakdown={"efectivo": 50_000, "transferencia": 150_000})
    check("abono mixto: solo el efectivo cambia lo esperado", cash()["totals"]["expected_cash"] - c4["totals"]["expected_cash"] == 50_000)
    void = layaway_service.void_layaway(db, SUPER, mixed["id"], {"reason": "Error de registro"})
    check("anular por error: caja vuelve y sin saldo", cash()["totals"]["expected_cash"] == c4["totals"]["expected_cash"] and void["credit_balance"] == 0)
    canc = layaway_service.cancel_layaway(db, SUPER, layaway(device(24, 1000))["id"], {"reason": "Ya no lo quiere"})
    check("cancelar: queda saldo", canc["credit_balance"] == 200_000)
    debt_dev = device(25, 0, debt_pending=True)
    debt_ap = layaway(debt_dev)
    s3 = sale([{"type": "device", "device_id": debt_dev["id"]}], layaway_id=debt_ap["id"])
    check("equipo con deuda pendiente: se puede entregar", s3["status"] == "completada")

    # ----------------------------------------------------- cobro garantía
    g_dev = device(30, 400_000)
    sale([{"type": "device", "device_id": g_dev["id"]}])
    claim = warranty_service.create_claim(db, SUPER, {"device_id": g_dev["id"], "reported_fault": "Pantalla rota"})
    c5 = cash()
    charged = warranty_service.charge_customer(db, SELLER, claim["id"], {"amount": 80_000, "reason": "Golpe del cliente"})
    check("garantía: cobro entra a caja", cash()["totals"]["expected_cash"] - c5["totals"]["expected_cash"] == 80_000 and charged["charge_amount"] == 80_000)
    check("garantía: no se confunde con la diferencia", charged["difference"] == 0)
    expect_error("garantía: un solo cobro", lambda: warranty_service.charge_customer(db, SUPER, claim["id"], {"amount": 1, "reason": "otro"}), 409)
    expect_error("garantía: no se anula con cobro", lambda: warranty_service.cancel_claim(db, SUPER, claim["id"], {"reason": "error"}), 409)
    check("garantía: resumen suma el cobro", warranty_service.get_summary(db, SUPER, store_id=store.id)["customer_charged"] >= 80_000)
    warranty_service.void_charge(db, SUPER, claim["id"])
    check("garantía: anular cobro devuelve caja", cash()["totals"]["expected_cash"] == c5["totals"]["expected_cash"])

    from flask import render_template

    def ticket():
        db.flush()
        return render_template(
            "warranty_ticket.html", **warranty_service.get_ticket_payload(db, SUPER, claim["id"])
        )

    def respond(**body):
        return warranty_service.set_responsible(db, SELLER, claim["id"], body)

    def expected():
        return cash()["totals"]["expected_cash"]

    def capital():
        return plante()["total_plante"] if "total_plante" in plante() else plante()["totals"]["total_plante"]

    # Quién responde por el daño: local (plante o caja), cliente o ambos.
    check("garantía: tras anular el cobro sigue respondiendo el cliente", "EL CLIENTE" in ticket() and "Por definir" in ticket())
    c6, p6 = expected(), capital()
    respond(responsible=None)
    check("recibo: por definir", "POR DEFINIR EN LA REVISIÓN" in ticket())
    row = respond(responsible="local", local_cost={"amount": 60_000, "cost_source": "plante"})
    check("costo del local desde el plante", row["local_cost_source"] == "plante" and expected() == c6 and p6 - capital() == 60_000, f"{p6} {capital()}")
    check("recibo: responde el local sin mostrar el costo", "EL LOCAL" in ticket() and "60.000" not in ticket())
    expect_error("costo del local: uno solo", lambda: respond(responsible="local", local_cost={"amount": 1}), 409)
    expect_error("no pasa a cliente con costo del local", lambda: respond(responsible="cliente"), 409)
    expect_error("no se anula con costo del local", lambda: warranty_service.cancel_claim(db, SUPER, claim["id"], {"reason": "error"}), 409)
    order = maintenance_service.create_maintenance(db, SUPER, {
        "store_id": store.id, "device_id": g_dev["id"], "technician_id": tech.id,
        "repair_type_id": db.scalars(select(RepairType.id)).first(), "estimated_hours": 2,
    })
    p7 = capital()  # En servicio no cuenta como inventario: se compara desde aquí.
    expect_error("mantenimiento: no repite el costo de la garantía", lambda: maintenance_service.return_maintenance(db, SUPER, order["id"], {"cost": 60_000}), 409)
    warranty_service.void_local_cost(db, SUPER, claim["id"])
    check("anular costo devuelve el plante", capital() - p7 == 60_000)
    respond(responsible="local", local_cost={"amount": 60_000, "cost_source": "caja"})
    check("costo del local desde la caja", c6 - expected() == 60_000 and capital() - p7 == 60_000)
    warranty_service.void_local_cost(db, SUPER, claim["id"])
    check("anular costo devuelve la caja", expected() == c6)
    respond(responsible="compartido", charge={"amount": 50_000, "reason": "Golpe"}, local_cost={"amount": 30_000, "cost_source": "caja"})
    check("compartido: entra el cobro y sale el costo", expected() - c6 == 20_000)
    check("recibo: compartido muestra lo que pagó", "EL LOCAL Y EL CLIENTE" in ticket() and "50.000" in ticket() and "30.000" not in ticket())
    warranty_service.void_local_cost(db, SUPER, claim["id"])
    maintenance_service.return_maintenance(db, SUPER, order["id"], {"cost": 25_000, "cost_source": "caja"})
    expect_error("garantía: no repite el costo del mantenimiento", lambda: respond(responsible="compartido", local_cost={"amount": 25_000}), 409)
    html = render_template("layaway_receipt.html", **layaway_service.get_receipt_payload(db, SUPER, ap["id"]))
    check("recibo de separado", "RECIBO DE SEPARADO" in html and ap["number"] in html and "300.000" in html)
    from services import invoice_service, telegram_service
    pay = sales_service.get_receipt_payload(db, SUPER, s2["id"])
    check("comprobante: muestra el abono", "Abono de apartado" in render_template("receipt.html", **pay))
    check("factura PDF", invoice_service.build_sale_invoice(pay)[:4] == b"%PDF")
    check("telegram: venta muestra el abono", "Abono de apartado" in telegram_service.sale_message(db, s2))
finally:
    db.rollback()
    db.close()

print("ERRORS:" + str(len(errors)))
