"""Endpoints de alertas de mantenimientos y préstamos."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import alert_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int
from utils.responses import ok
from utils.validations import get_json_object

alerts_bp = Blueprint("alerts", __name__, url_prefix="/api/alerts")


@alerts_bp.get("/summary")
@login_required
def summary():
    actor = get_current_user()
    require_permission(actor, "alerts")
    db = get_db()
    return ok(alert_service.get_summary(db, actor, store_id=query_int("store_id")))


@alerts_bp.get("")
@login_required
def list_alerts():
    actor = get_current_user()
    require_permission(actor, "alerts")
    db = get_db()
    return ok(alert_service.get_alerts(db, actor, store_id=query_int("store_id")))


@alerts_bp.post("/state")
@login_required
def set_state():
    actor = get_current_user()
    require_permission(actor, "alerts")
    db = get_db()
    state = alert_service.set_state(db, actor, get_json_object())
    db.commit()
    return ok(state)
