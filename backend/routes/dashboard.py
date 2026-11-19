"""Endpoints del dashboard."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import dashboard_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int
from utils.responses import ok

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.get("")
@login_required
def dashboard():
    actor = get_current_user()
    require_permission(actor, "dashboard")
    db = get_db()
    return ok(
        dashboard_service.get_dashboard(
            db,
            actor,
            store_id=query_int("store_id"),
            days=query_int("days") or 7,
        )
    )
