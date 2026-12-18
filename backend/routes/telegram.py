"""Telegram: vinculación del chat del administrador y webhook de comandos."""

from __future__ import annotations

import json
import logging

from flask import Blueprint, request

from database import get_db
from services import telegram_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.responses import ok

telegram_bp = Blueprint("telegram", __name__, url_prefix="/api/telegram")
logger = logging.getLogger("monster.telegram")


@telegram_bp.get("/link")
@login_required
def link_status():
    actor = get_current_user()
    return ok(telegram_service.link_status(get_db(), actor))


@telegram_bp.post("/link")
@login_required
def create_link():
    actor = get_current_user()
    db = get_db()
    result = telegram_service.create_link_code(db, actor)
    db.commit()
    return ok(result)


@telegram_bp.delete("/link")
@login_required
def delete_link():
    actor = get_current_user()
    db = get_db()
    result = telegram_service.unlink(db, actor)
    db.commit()
    return ok(result)


@telegram_bp.post("/test")
@login_required
def send_test():
    actor = get_current_user()
    return ok(telegram_service.send_test(get_db(), actor))


@telegram_bp.post("/update")
def update():
    """Update de Telegram reenviado por el Worker, firmado con el token del bot."""
    body = request.get_data(cache=False) or b""
    if len(body) > 64 * 1024:
        raise ApiError("Solicitud demasiado grande.", 413)
    if not telegram_service.verify_signature(body, request.headers.get("X-Monster-Signature")):
        raise ApiError("Firma no válida.", 403)
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise ApiError("JSON no válido.", 400) from exc
    if not isinstance(payload, dict):
        raise ApiError("JSON no válido.", 400)
    db = get_db()
    telegram_service.handle_update(db, payload)
    db.commit()
    return ok({"handled": True})
