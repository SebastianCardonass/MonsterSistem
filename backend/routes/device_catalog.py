"""Endpoints de marcas y modelos editables (portátiles)."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import device_catalog_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_any_permission, require_permission
from utils.query import query_flag, query_text
from utils.responses import ok
from utils.validations import get_json_object

device_catalog_bp = Blueprint(
    "device_catalog", __name__, url_prefix="/api/device-catalog"
)


@device_catalog_bp.get("/options")
@login_required
def list_options():
    actor = get_current_user()
    require_any_permission(actor, "catalog", "inventory", "inventory_view", "purchases_used")
    db = get_db()
    return ok(
        device_catalog_service.list_options(
            db,
            kind=query_text("kind") or "laptop",
            brand=query_text("brand"),
            include_inactive=query_flag("include_inactive", False),
        )
    )


@device_catalog_bp.post("/options")
@login_required
def create_option():
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    option = device_catalog_service.create_option(db, actor, get_json_object())
    db.commit()
    return ok(option, status=201)


@device_catalog_bp.put("/options/<int:option_id>")
@login_required
def update_option(option_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    option = device_catalog_service.update_option(db, actor, option_id, get_json_object())
    db.commit()
    return ok(option)


@device_catalog_bp.delete("/options/<int:option_id>")
@login_required
def delete_option(option_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    device_catalog_service.delete_option(db, actor, option_id)
    db.commit()
    return ok({"deleted": True, "id": option_id})
