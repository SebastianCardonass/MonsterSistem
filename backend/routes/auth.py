"""Endpoints de autenticación y sesión."""

from __future__ import annotations

from flask import Blueprint, request

from config import Config
from database import get_db
from services import settings_service
from services.auth_service import authenticate, change_password
from utils.audit import log_audit
from utils.auth import (
    clear_auth_cookies,
    client_ip,
    create_access_token,
    generate_csrf_token,
    get_current_user,
    login_required,
    set_auth_cookies,
    set_csrf_cookie,
)
from utils.errors import ApiError
from utils.permissions import get_permissions
from utils.responses import ok
from utils.serializers import serialize_user
from utils.store_access import activate_store, assigned_stores
from utils.validations import get_json_object, require_int, require_text, validate_password

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _session_payload(db, user, csrf_token: str) -> dict:
    return {
        "user": serialize_user(db, user),
        # Tiendas entre las que puede cambiar un administrador.
        "stores": [
            {"id": store.id, "name": store.name, "code": store.code}
            for store in assigned_stores(db, user)
        ],
        "permissions": get_permissions(user.role),
        "csrf_token": csrf_token,
        "config": {
            "timezone": Config.STORE_TIMEZONE,
            "currency": "COP",
            "loan_alert_days": Config.LOAN_ALERT_DAYS,
            "ticket_width_mm": settings_service.effective_ticket_width(
                db, user.store_id
            ),
            "session_hours": Config.SESSION_HOURS,
        },
    }


@auth_bp.post("/login")
def login():
    data = get_json_object()
    email = require_text(data, "email", "El correo electrónico", 3, 150)
    password = require_text(data, "password", "La contraseña", 1, 200)

    db = get_db()
    user = authenticate(db, email, password, ip=client_ip())
    csrf_token = generate_csrf_token()
    token = create_access_token(user)

    log_audit(
        db,
        user=user,
        action="login",
        entity_type="user",
        entity_id=user.id,
        store_id=user.store_id,
        details={"email": user.email},
    )
    db.commit()
    db.refresh(user)

    response = ok(_session_payload(db, user, csrf_token))
    set_auth_cookies(response, token, csrf_token)
    return response


@auth_bp.get("/me")
@login_required
def me():
    db = get_db()
    user = get_current_user()
    csrf_token = request.cookies.get(Config.CSRF_COOKIE_NAME)
    if not csrf_token:
        csrf_token = generate_csrf_token()
        response = ok(_session_payload(db, user, csrf_token))
        set_csrf_cookie(response, csrf_token)
        return response
    return ok(_session_payload(db, user, csrf_token))


@auth_bp.post("/switch-store")
@login_required
def switch_store():
    """Cambia la tienda activa de esta sesión sin volver a iniciar sesión."""
    store_id = require_int(get_json_object(), "store_id", "La tienda")
    db = get_db()
    user = get_current_user()
    previous = user.store_id
    if not activate_store(db, user, store_id):
        raise ApiError("No tienes acceso a esa tienda.", 403)
    if store_id != previous:
        log_audit(
            db,
            user=user,
            action="switch_store",
            entity_type="store",
            entity_id=store_id,
            store_id=store_id,
            details={"from_store_id": previous},
        )
        db.commit()

    csrf_token = request.cookies.get(Config.CSRF_COOKIE_NAME) or generate_csrf_token()
    response = ok(_session_payload(db, user, csrf_token))
    set_auth_cookies(response, create_access_token(user), csrf_token)
    return response


@auth_bp.post("/logout")
def logout():
    db = get_db()
    user = get_current_user()
    if user is not None:
        log_audit(
            db,
            user=user,
            action="logout",
            entity_type="user",
            entity_id=user.id,
            store_id=user.store_id,
        )
        db.commit()

    response = ok({"message": "Sesión cerrada correctamente."})
    clear_auth_cookies(response)
    return response


@auth_bp.post("/change-password")
@login_required
def change_my_password():
    data = get_json_object()
    current = require_text(data, "current_password", "La contraseña actual", 1, 200)
    new = validate_password(str(data.get("new_password", "")), field="new_password")

    db = get_db()
    user = get_current_user()
    change_password(db, user, current, new)
    log_audit(
        db,
        user=user,
        action="change_password",
        entity_type="user",
        entity_id=user.id,
        store_id=user.store_id,
    )
    db.commit()
    db.refresh(user)

    # El cambio invalida los JWT anteriores; se renueva solo la sesión actual.
    csrf_token = request.cookies.get(Config.CSRF_COOKIE_NAME) or generate_csrf_token()
    response = ok({"message": "Contraseña actualizada correctamente."})
    set_auth_cookies(response, create_access_token(user), csrf_token)
    return response
