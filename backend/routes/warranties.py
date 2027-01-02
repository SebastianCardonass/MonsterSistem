"""Endpoints del módulo de garantías."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import telegram_service, warranty_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

warranties_bp = Blueprint("warranties", __name__, url_prefix="/api/warranties")


def _require(actor) -> None:
    require_permission(actor, "warranties")


@warranties_bp.get("")
@login_required
def list_claims():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    limit = query_int("limit") or 200
    rows = warranty_service.list_claims(
        db,
        actor,
        store_id=query_int("store_id"),
        search=query_text("search"),
        status=query_text("status"),
        limit=max(1, min(limit, 500)),
    )
    return ok(rows)


@warranties_bp.get("/summary")
@login_required
def summary():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(warranty_service.get_summary(db, actor, store_id=query_int("store_id")))


@warranties_bp.get("/options")
@login_required
def form_options():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(
        warranty_service.get_form_options(
            db, actor, store_id=query_int("store_id")
        )
    )


@warranties_bp.get("/lookup")
@login_required
def lookup():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(
        warranty_service.lookup(
            db, actor, code=query_text("imei") or query_text("code")
        )
    )


@warranties_bp.post("")
@login_required
def create_claim():
    actor = get_current_user()
    _require(actor)
    db = get_db()
    claim = warranty_service.create_claim(db, actor, get_json_object())
    db.commit()
    telegram_service.notify_warranty(db, claim)
    return ok(claim, status=201)


@warranties_bp.get("/<int:claim_id>")
@login_required
def get_claim(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(warranty_service.get_claim(db, actor, claim_id))


@warranties_bp.put("/<int:claim_id>")
@login_required
def update_claim(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    claim = warranty_service.update_claim(db, actor, claim_id, get_json_object())
    db.commit()
    return ok(claim)


@warranties_bp.post("/<int:claim_id>/status")
@login_required
def change_status(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    claim = warranty_service.change_status(db, actor, claim_id, get_json_object())
    db.commit()
    return ok(claim)


@warranties_bp.post("/<int:claim_id>/cancel")
@login_required
def cancel_claim(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    claim = warranty_service.cancel_claim(db, actor, claim_id, get_json_object())
    db.commit()
    return ok(claim)


@warranties_bp.post("/<int:claim_id>/charge")
@login_required
def charge_customer(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    claim = warranty_service.charge_customer(db, actor, claim_id, get_json_object())
    db.commit()
    warranty_service.notify_charge(db, claim)
    return ok(claim)


@warranties_bp.post("/<int:claim_id>/charge/void")
@login_required
def void_charge(claim_id: int):
    actor = get_current_user()
    require_permission(actor, "sales_cancel")
    db = get_db()
    claim = warranty_service.void_charge(db, actor, claim_id)
    db.commit()
    return ok(claim)


@warranties_bp.post("/<int:claim_id>/responsible")
@login_required
def set_responsible(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    data = get_json_object()
    claim = warranty_service.set_responsible(db, actor, claim_id, data)
    db.commit()
    if data.get("charge"):
        warranty_service.notify_charge(db, claim)
    return ok(claim)


@warranties_bp.post("/<int:claim_id>/local-cost/void")
@login_required
def void_local_cost(claim_id: int):
    actor = get_current_user()
    require_permission(actor, "sales_cancel")
    db = get_db()
    claim = warranty_service.void_local_cost(db, actor, claim_id)
    db.commit()
    return ok(claim)


@warranties_bp.get("/<int:claim_id>/replacement-options")
@login_required
def replacement_options(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    return ok(
        warranty_service.replacement_options(
            db, actor, claim_id, store_id=query_int("store_id")
        )
    )


@warranties_bp.post("/<int:claim_id>/exchange")
@login_required
def exchange_device(claim_id: int):
    actor = get_current_user()
    _require(actor)
    db = get_db()
    claim = warranty_service.exchange_device(db, actor, claim_id, get_json_object())
    db.commit()
    telegram_service.notify_warranty(db, claim, exchange=True)
    return ok(claim)
