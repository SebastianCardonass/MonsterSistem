"""Endpoints de preferencias de dispositivos por usuario."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import device_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.responses import ok
from utils.validations import get_json_object

devices_bp = Blueprint("devices", __name__, url_prefix="/api/devices")


@devices_bp.get("")
@login_required
def list_devices():
    actor = get_current_user()
    require_permission(actor, "devices")
    return ok(device_service.get_user_devices(get_db(), actor))


@devices_bp.put("/<device_type>")
@login_required
def save_device(device_type: str):
    actor = get_current_user()
    require_permission(actor, "devices")
    db = get_db()
    device = device_service.upsert_user_device(db, actor, device_type, get_json_object())
    db.commit()
    return ok(device)


@devices_bp.post("/<device_type>/tested")
@login_required
def mark_tested(device_type: str):
    actor = get_current_user()
    require_permission(actor, "devices")
    db = get_db()
    device = device_service.mark_user_device_tested(
        db, actor, device_type, get_json_object()
    )
    db.commit()
    return ok(device)


@devices_bp.delete("/<device_type>")
@login_required
def delete_device(device_type: str):
    actor = get_current_user()
    require_permission(actor, "devices")
    db = get_db()
    result = device_service.delete_user_device(db, actor, device_type)
    db.commit()
    return ok(result)
