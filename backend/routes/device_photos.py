"""Endpoints de fotos obligatorias de equipos."""

from __future__ import annotations

from flask import Blueprint, request

from database import get_db
from services import device_photo_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.permissions import require_any_permission
from utils.query import query_int, query_text
from utils.responses import ok

device_photos_bp = Blueprint("device_photos", __name__, url_prefix="/api/device-photos")

_PERMISSIONS = ("inventory", "inventory_view", "purchases_used")


def _actor():
    actor = get_current_user()
    require_any_permission(actor, *_PERMISSIONS)
    return actor


@device_photos_bp.get("/devices")
@login_required
def list_devices():
    actor = _actor()
    limit = query_int("limit") or 100
    return ok(
        device_photo_service.list_devices(
            get_db(),
            actor,
            store_id=query_int("store_id"),
            status=query_text("status"),
            search=query_text("search"),
            limit=max(1, min(limit, 300)),
        )
    )


@device_photos_bp.get("/pending-count")
@login_required
def pending_count():
    actor = _actor()
    return ok(
        {
            "pending_count": device_photo_service.pending_count(
                get_db(), actor, store_id=query_int("store_id")
            ),
            "min_photos": device_photo_service.MIN_PHOTOS,
        }
    )


@device_photos_bp.get("/devices/<int:device_id>")
@login_required
def get_device(device_id: int):
    actor = _actor()
    return ok(device_photo_service.get_device(get_db(), actor, device_id))


@device_photos_bp.post("/devices/<int:device_id>/photos")
@login_required
def upload_photo(device_id: int):
    actor = _actor()
    upload = request.files.get("photo")
    if upload is None:
        raise ApiError("Selecciona una foto.", 422, {"photo": "Foto obligatoria."})
    db = get_db()
    result = device_photo_service.upload_photo(db, actor, device_id, upload.read())
    db.commit()
    return ok(result, status=201)


@device_photos_bp.delete("/photos/<int:photo_id>")
@login_required
def delete_photo(photo_id: int):
    actor = _actor()
    db = get_db()
    result = device_photo_service.delete_photo(db, actor, photo_id)
    db.commit()
    return ok(result)
