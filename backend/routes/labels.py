"""Endpoints de etiquetas y códigos de barras."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import label_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

labels_bp = Blueprint("labels", __name__, url_prefix="/api/labels")


@labels_bp.get("/config")
@login_required
def get_config():
    actor = get_current_user()
    require_permission(actor, "labels")
    db = get_db()
    return ok(
        label_service.get_config(db, actor, store_id=query_int("store_id"))
    )


@labels_bp.get("/candidates")
@login_required
def candidates():
    actor = get_current_user()
    require_permission(actor, "labels")
    db = get_db()
    limit = query_int("limit") or 50
    rows = label_service.list_candidates(
        db,
        actor,
        store_id=query_int("store_id"),
        search=query_text("search"),
        kind=query_text("kind") or "device",
        device_id=query_int("device_id") or query_int("device"),
        order_id=query_int("order_id") or query_int("order"),
        limit=max(1, min(limit, 200)),
    )
    return ok(rows)


@labels_bp.post("/print")
@login_required
def print_labels():
    actor = get_current_user()
    require_permission(actor, "labels")
    db = get_db()
    result = label_service.log_print(db, actor, get_json_object())
    db.commit()
    return ok(result, status=201)
