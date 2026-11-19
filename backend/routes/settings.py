"""Endpoints de configuración de impresión y etiquetas."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import settings_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int
from utils.responses import ok
from utils.validations import get_json_object

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")


@settings_bp.get("/print")
@login_required
def get_print_settings():
    actor = get_current_user()
    require_permission(actor, "settings")
    db = get_db()
    return ok(
        settings_service.get_print_settings(db, actor, query_int("store_id"))
    )


@settings_bp.put("/print")
@login_required
def update_print_settings():
    actor = get_current_user()
    require_permission(actor, "settings")
    db = get_db()
    result = settings_service.update_print_settings(
        db, actor, get_json_object(), query_int("store_id")
    )
    db.commit()
    return ok(result)
