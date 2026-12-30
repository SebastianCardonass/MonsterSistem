"""WhatsApp: vinculación del administrador y webhook de Meta."""

from __future__ import annotations

import json

from flask import Blueprint, make_response, request

from database import get_db
from services import whatsapp_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.responses import ok

whatsapp_bp = Blueprint("whatsapp", __name__, url_prefix="/api/whatsapp")


@whatsapp_bp.get("/link")
@login_required
def link_status():
    return ok(whatsapp_service.link_status(get_db(), get_current_user()))


@whatsapp_bp.post("/link")
@login_required
def create_link():
    actor = get_current_user()
    db = get_db()
    result = whatsapp_service.create_link_code(db, actor)
    db.commit()
    return ok(result)


@whatsapp_bp.delete("/link")
@login_required
def delete_link():
    actor = get_current_user()
    db = get_db()
    result = whatsapp_service.unlink(db, actor)
    db.commit()
    return ok(result)


@whatsapp_bp.get("/webhook")
def verify_webhook():
    """Meta llama una vez aquí al guardar la URL del webhook."""
    if not whatsapp_service.verify_challenge(
        request.args.get("hub.mode"), request.args.get("hub.verify_token")
    ):
        raise ApiError("Token de verificación no válido.", 403)
    response = make_response(request.args.get("hub.challenge", ""))
    response.headers["Content-Type"] = "text/plain; charset=utf-8"
    return response


@whatsapp_bp.post("/webhook")
def webhook():
    """Mensajes entrantes, firmados por Meta con el App Secret."""
    body = request.get_data(cache=False) or b""
    if not whatsapp_service.verify_signature(body, request.headers.get("X-Hub-Signature-256")):
        raise ApiError("Firma no válida.", 403)
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise ApiError("JSON no válido.", 400) from exc
    if not isinstance(payload, dict):
        raise ApiError("JSON no válido.", 400)
    db = get_db()
    jobs = whatsapp_service.receive(db, payload)
    db.commit()
    whatsapp_service.enqueue(jobs)
    return ok({"received": True})
