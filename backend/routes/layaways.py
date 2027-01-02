"""Endpoints de apartados."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import layaway_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

layaways_bp = Blueprint("layaways", __name__, url_prefix="/api/layaways")


@layaways_bp.get("")
@login_required
def list_layaways():
    actor = get_current_user()
    require_permission(actor, "sales")
    return ok(
        layaway_service.list_layaways(
            get_db(),
            actor,
            store_id=query_int("store_id"),
            status=query_text("status"),
            search=query_text("search"),
            limit=max(1, min(query_int("limit") or 200, 500)),
        )
    )


@layaways_bp.post("")
@login_required
def create_layaway():
    actor = get_current_user()
    require_permission(actor, "sales")
    db = get_db()
    layaway = layaway_service.create_layaway(db, actor, get_json_object())
    db.commit()
    layaway_service.notify_created(db, layaway)
    return ok(layaway, status=201)


@layaways_bp.get("/<int:layaway_id>")
@login_required
def get_layaway(layaway_id: int):
    actor = get_current_user()
    require_permission(actor, "sales")
    return ok(layaway_service.get_layaway(get_db(), actor, layaway_id))


@layaways_bp.post("/<int:layaway_id>/cancel")
@login_required
def cancel_layaway(layaway_id: int):
    actor = get_current_user()
    require_permission(actor, "sales")
    db = get_db()
    layaway = layaway_service.cancel_layaway(db, actor, layaway_id, get_json_object())
    db.commit()
    return ok(layaway)


@layaways_bp.post("/<int:layaway_id>/void")
@login_required
def void_layaway(layaway_id: int):
    actor = get_current_user()
    require_permission(actor, "sales_cancel")
    db = get_db()
    layaway = layaway_service.void_layaway(db, actor, layaway_id, get_json_object())
    db.commit()
    return ok(layaway)
