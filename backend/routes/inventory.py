"""Endpoints de inventario: stock, dispositivos y escaneo."""

from __future__ import annotations

from flask import Blueprint, request

from database import get_db
from services import debt_service, inventory_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.permissions import require_any_permission, require_permission
from utils.query import query_flag, query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object, parse_bool

inventory_bp = Blueprint("inventory", __name__, url_prefix="/api/inventory")


def _require_read(actor) -> None:
    require_any_permission(actor, "inventory", "inventory_view")


@inventory_bp.get("/summary")
@login_required
def summary():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(inventory_service.get_summary(db, actor, store_id=query_int("store_id")))


@inventory_bp.get("/position")
@login_required
def position():
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    return ok(inventory_service.get_position(
        db, actor, store_id=query_int("store_id"),
        include_capital=query_flag("include_capital", True),
    ))


@inventory_bp.get("/stock")
@login_required
def list_stock():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    rows = inventory_service.list_stock(
        db,
        actor,
        store_id=query_int("store_id"),
        category_id=query_int("category_id"),
        search=query_text("search"),
        low_stock=query_flag("low_stock", False),
        include_zero=query_flag("include_zero", True),
    )
    return ok(rows)


@inventory_bp.get("/movements")
@login_required
def list_movements():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    limit = query_int("limit") or 100
    rows = inventory_service.list_movements(
        db,
        actor,
        store_id=query_int("store_id"),
        product_id=query_int("product_id"),
        limit=max(1, min(limit, 300)),
    )
    return ok(rows)


@inventory_bp.post("/adjust")
@login_required
def adjust_stock():
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    row = inventory_service.adjust_stock(db, actor, get_json_object())
    db.commit()
    return ok(row)


@inventory_bp.put("/min-stock")
@login_required
def update_min_stock():
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    row = inventory_service.update_min_stock(db, actor, get_json_object())
    db.commit()
    return ok(row)


@inventory_bp.get("/devices/lookup")
@login_required
def lookup_device():
    actor = get_current_user()
    require_any_permission(actor, "inventory", "inventory_view", "purchases", "purchases_used")
    db = get_db()
    return ok(
        inventory_service.lookup_device_by_imei(
            db,
            actor,
            query_text("imei") or query_text("code"),
        )
    )


@inventory_bp.get("/devices")
@login_required
def list_devices():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    limit = query_int("limit") or 200
    rows = inventory_service.list_devices(
        db,
        actor,
        store_id=query_int("store_id"),
        category_id=query_int("category_id"),
        status=query_text("status"),
        search=query_text("search"),
        cost_pending=query_flag("cost_pending", False),
        limit=max(1, min(limit, 500)),
    )
    return ok(rows)


@inventory_bp.post("/devices")
@login_required
def create_device():
    actor = get_current_user()
    require_any_permission(actor, "inventory", "inventory_view")
    db = get_db()
    data = get_json_object()
    debt_pending = parse_bool(data.get("debt_pending"), False)
    has_debt = parse_bool(data.get("has_debt"), False) and not debt_pending
    if not has_debt and not debt_pending:
        raw_amt = data.get("debt_amount")
        try:
            amt = float(raw_amt or 0)
        except (ValueError, TypeError):
            amt = 0.0
        if amt > 0 and (data.get("debt_creditor_name") or data.get("debt_creditor_person_id") or data.get("creditor_person_id") or data.get("supplier_id")):
            has_debt = True
    if has_debt:
        require_any_permission(actor, "debts", "inventory")
    device = inventory_service.create_device(db, actor, data)
    if has_debt:
        device["debt"] = debt_service.create_debt(
            db,
            actor,
            {
                "device_id": device["id"],
                "total_amount": data.get("debt_amount"),
                "creditor_person_id": data.get("debt_creditor_person_id") or data.get("creditor_person_id") or data.get("supplier_id"),
                "creditor_name": data.get("debt_creditor_name") or data.get("creditor_name") or data.get("supplier_name"),
                "due_date": data.get("debt_due_date") or data.get("due_date"),
                "notes": data.get("debt_notes") or data.get("notes"),
            },
        )
    db.commit()
    return ok(device, status=201)


@inventory_bp.get("/devices/deleted")
@login_required
def list_deleted_devices():
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    return ok(inventory_service.list_deleted_devices(db, actor, store_id=query_int("store_id")))


@inventory_bp.get("/devices/<int:device_id>")
@login_required
def get_device(device_id: int):
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(
        inventory_service.get_device(
            db,
            actor,
            device_id,
            include_events=query_flag("include_events", False),
        )
    )


@inventory_bp.put("/devices/<int:device_id>")
@login_required
def update_device(device_id: int):
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    device = inventory_service.update_device(db, actor, device_id, get_json_object())
    db.commit()
    return ok(device)


@inventory_bp.post("/devices/<int:device_id>/delete")
@login_required
def delete_device(device_id: int):
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    result = inventory_service.delete_device(db, actor, device_id, get_json_object())
    db.commit()
    return ok(result)


@inventory_bp.put("/devices/<int:device_id>/cost")
@login_required
def set_pending_cost(device_id: int):
    actor = get_current_user()
    require_permission(actor, "inventory")
    db = get_db()
    device = inventory_service.set_pending_cost(db, actor, device_id, get_json_object())
    db.commit()
    return ok(device)


@inventory_bp.get("/devices/<int:device_id>/events")
@login_required
def device_events(device_id: int):
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(inventory_service.get_device_events(db, actor, device_id))


@inventory_bp.post("/scan")
@login_required
def scan():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    payload = get_json_object()
    code = payload.get("code")
    if code is None:
        code = payload.get("imei") or payload.get("barcode")
    if not isinstance(code, str):
        raise ApiError("Escribe o escanea un código.", 422, {"code": "Código obligatorio."})
    result = inventory_service.scan_code(
        db,
        actor,
        code,
        store_id=payload.get("store_id"),
    )
    return ok(result)
