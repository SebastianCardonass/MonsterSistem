"""Vitrina pública: enlaces por tienda (admin) y catálogo sin sesión."""

from __future__ import annotations

from io import BytesIO

from flask import Blueprint, send_file

from database import get_db
from services import vitrina_service
from utils.auth import get_current_user, login_required
from utils.query import query_int
from utils.responses import ok
from utils.validations import get_json_object

vitrina_bp = Blueprint("vitrina", __name__, url_prefix="/api/vitrina")


@vitrina_bp.get("/links")
@login_required
def list_links():
    return ok(vitrina_service.list_links(get_db(), get_current_user(), store_id=query_int("store_id")))


@vitrina_bp.post("/links")
@login_required
def create_link():
    db = get_db()
    link = vitrina_service.create_link(db, get_current_user(), get_json_object())
    db.commit()
    return ok(link, status=201)


@vitrina_bp.delete("/links/<int:link_id>")
@login_required
def revoke_link(link_id: int):
    db = get_db()
    result = vitrina_service.revoke_link(db, get_current_user(), link_id)
    db.commit()
    return ok(result)


# --- Público: sin sesión, solo con el token secreto -------------------------
@vitrina_bp.get("/public/<token>")
def public_catalog(token: str):
    db = get_db()
    data = vitrina_service.public_catalog(db, token)
    db.commit()
    return ok(data)


def _attachment(data: bytes, mimetype: str, filename: str):
    response = send_file(
        BytesIO(data), mimetype=mimetype, as_attachment=True, download_name=filename, max_age=0
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@vitrina_bp.get("/public/<token>/photos/<int:photo_id>")
def download_photo(token: str, photo_id: int):
    data, mimetype, filename = vitrina_service.download_photo(get_db(), token, photo_id)
    return _attachment(data, mimetype, filename)


@vitrina_bp.get("/public/<token>/photos/<int:photo_id>/view")
def view_photo(token: str, photo_id: int):
    data, mimetype, _ = vitrina_service.download_photo(get_db(), token, photo_id)
    response = send_file(BytesIO(data), mimetype=mimetype, max_age=0)
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@vitrina_bp.get("/public/<token>/devices/<int:device_id>/photos.zip")
def download_device_zip(token: str, device_id: int):
    data, filename = vitrina_service.download_device_zip(get_db(), token, device_id)
    return _attachment(data, "application/zip", filename)
