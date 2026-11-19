"""Endpoints de deudas por objeto de inventario, abonos y cierre de equipos con deuda."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import debt_closing_service, debt_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_any_permission, require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

debts_bp = Blueprint("debts", __name__, url_prefix="/api/debts")


def _require(actor) -> None:
    require_any_permission(actor, "debts", "suppliers", "inventory")


@debts_bp.get("")
@login_required
def list_debts():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    limit = query_int("limit") or 200
    rows = debt_service.list_debts(
        db,
        actor,
        store_id=query_int("store_id"),
        creditor_person_id=query_int("creditor_person_id"),
        creditor_name=query_text("creditor_name"),
        search=query_text("search"),
        status=query_text("status"),
        limit=max(1, min(limit, 500)),
    )
    return ok(rows)


@debts_bp.get("/summary")
@login_required
def debt_summary():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(
        debt_service.get_summary(db, actor, store_id=query_int("store_id"))
    )


@debts_bp.get("/by-supplier")
@login_required
def debts_by_supplier():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    all_people = query_text("all") in ("1", "true", "yes")
    return ok(
        debt_service.get_debts_by_supplier(
            db,
            actor,
            store_id=query_int("store_id"),
            include_all_people=all_people,
        )
    )


@debts_bp.post("")
@login_required
def create_debt():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    debt = debt_service.create_debt(db, actor, get_json_object())
    db.commit()
    return ok(debt, status=201)


@debts_bp.get("/pending-devices")
@login_required
def pending_devices():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(
        debt_service.list_pending_devices(
            db,
            actor,
            store_id=query_int("store_id"),
            supplier_id=query_int("supplier_id") or query_int("creditor_person_id"),
        )
    )


@debts_bp.post("/pending-devices/<int:device_id>/define")
@login_required
def define_pending_device(device_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    debt = debt_service.define_device_debt(db, actor, device_id, get_json_object())
    db.commit()
    return ok(debt, status=201)


@debts_bp.get("/closings/summary")
@login_required
def debt_closing_summary():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(
        debt_closing_service.get_closing(
            db,
            actor,
            store_id=query_int("store_id"),
            business_date=query_text("business_date"),
            from_date=query_text("from_date"),
        )
    )


@debts_bp.get("/closings")
@login_required
def list_debt_closings():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    limit = query_int("limit") or 120
    return ok(
        debt_closing_service.list_closings(
            db,
            actor,
            store_id=query_int("store_id"),
            limit=max(1, min(limit, 500)),
        )
    )


@debts_bp.post("/closings")
@login_required
def close_debt_day():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    payload = debt_closing_service.close_day(db, actor, get_json_object())
    db.commit()
    return ok(payload)


@debts_bp.get("/<int:debt_id>")
@login_required
def get_debt(debt_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(debt_service.get_debt(db, actor, debt_id))


@debts_bp.put("/<int:debt_id>")
@login_required
def update_debt(debt_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    debt = debt_service.update_debt(db, actor, debt_id, get_json_object())
    db.commit()
    return ok(debt)


@debts_bp.delete("/<int:debt_id>")
@login_required
def delete_debt(debt_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    debt_service.delete_debt(db, actor, debt_id)
    db.commit()
    return ok({"deleted": True})


@debts_bp.post("/<int:debt_id>/payments")
@login_required
def create_payment(debt_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    debt = debt_service.register_payment(db, actor, debt_id, get_json_object())
    db.commit()
    return ok(debt, status=201)
