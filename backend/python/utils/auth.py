"""Autenticación: bcrypt, JWT en cookie httpOnly y utilidades de sesión."""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Callable, Optional

import bcrypt
import jwt
from flask import Response, g, request

from config import Config
from database import get_db
from models import User
from utils.errors import ApiError
from utils.store_access import activate_store

_TOKEN_SUBJECT_RE = re.compile(r"^\d+$")


# ---------------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ApiError("La contraseña no puede superar 72 bytes.", 422)
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _password_fingerprint(password_hash: str) -> str:
    """Huella del hash actual; cambia al cambiar la contraseña e invalida JWT."""
    return hmac.new(
        Config.SECRET_KEY.encode("utf-8"),
        (password_hash or "").encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


# ---------------------------------------------------------------------------
# JWT / cookies
# ---------------------------------------------------------------------------
def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "store_id": user.store_id,
        "ph": _password_fingerprint(user.password_hash),
        "iat": now,
        "exp": now + timedelta(hours=Config.SESSION_HOURS),
    }
    return jwt.encode(payload, Config.SECRET_KEY, algorithm=Config.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(
            token,
            Config.SECRET_KEY,
            algorithms=[Config.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        if not _TOKEN_SUBJECT_RE.match(str(payload.get("sub", ""))):
            return None
        return payload
    except jwt.PyJWTError:
        return None


def set_auth_cookies(response: Response, token: str, csrf_token: str) -> None:
    max_age = Config.SESSION_HOURS * 3600
    common = {
        "max_age": max_age,
        "path": "/",
        "samesite": "Lax",
        "secure": Config.COOKIE_SECURE,
    }
    response.set_cookie(Config.AUTH_COOKIE_NAME, token, httponly=True, **common)
    # Cookie CSRF legible por JS (double-submit). No es un secreto de sesión.
    response.set_cookie(Config.CSRF_COOKIE_NAME, csrf_token, httponly=False, **common)


def set_csrf_cookie(response: Response, csrf_token: str) -> None:
    response.set_cookie(
        Config.CSRF_COOKIE_NAME,
        csrf_token,
        max_age=Config.SESSION_HOURS * 3600,
        path="/",
        samesite="Lax",
        secure=Config.COOKIE_SECURE,
        httponly=False,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(Config.AUTH_COOKIE_NAME, path="/")
    response.delete_cookie(Config.CSRF_COOKIE_NAME, path="/")


def generate_csrf_token() -> str:
    import secrets

    return secrets.token_urlsafe(32)


# ---------------------------------------------------------------------------
# Usuario actual y decoradores
# ---------------------------------------------------------------------------
def get_current_user() -> Optional[User]:
    if hasattr(g, "_monster_user"):
        return g._monster_user  # type: ignore[attr-defined]

    g._monster_user = None  # type: ignore[attr-defined]
    token = request.cookies.get(Config.AUTH_COOKIE_NAME)
    if not token:
        return None

    payload = decode_access_token(token)
    if not payload:
        return None

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None

    db = get_db()
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None or not user.is_active:
        return None

    # Un cambio o restablecimiento de contraseña invalida los JWT anteriores.
    if not hmac.compare_digest(
        str(payload.get("ph", "")), _password_fingerprint(user.password_hash)
    ):
        return None

    # La sesión recuerda la tienda elegida. Si ya no está asignada, se vuelve
    # a la principal.
    claim = payload.get("store_id")
    if claim is not None and claim != user.home_store_id:
        activate_store(db, user, claim)

    g._monster_user = user  # type: ignore[attr-defined]
    return user


def login_required(view: Callable):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user is None:
            raise ApiError("Debes iniciar sesión para continuar.", 401)
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles: str):
    def decorator(view: Callable):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if user is None:
                raise ApiError("Debes iniciar sesión para continuar.", 401)
            if user.role not in allowed_roles:
                raise ApiError("No tienes permisos para realizar esta acción.", 403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def client_ip() -> Optional[str]:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return (request.remote_addr or "")[:45] or None
