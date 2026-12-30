"""Lógica de autenticación y contraseñas."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Store, User
from utils import login_throttle
from utils.auth import hash_password, verify_password
from utils.errors import ApiError
from utils.store_access import activate_store, assigned_stores

# Hash fijo para igualar el tiempo de respuesta cuando el correo no existe.
_DUMMY_HASH = "$2b$12$d73cbiB0WPbwJlVulDrvx.rTpXwnI6MnAXIR4CxWzu9TYXDsh81/m"


def authenticate(
    db: Session, email: str, password: str, ip: str | None = None
) -> User:
    normalized = email.strip().lower()

    if login_throttle.is_blocked(normalized, ip):
        raise ApiError(
            "Demasiados intentos fallidos. Espera 15 minutos e inténtalo de nuevo.",
            429,
        )

    stmt = select(User).where(
        func.lower(User.email) == normalized,
        User.deleted_at.is_(None),
    )
    user = db.execute(stmt).scalar_one_or_none()

    if user is None:
        verify_password(password, _DUMMY_HASH)
        login_throttle.register_failure(normalized, ip)
        raise ApiError("Correo o contraseña incorrectos.", 401)

    if not verify_password(password, user.password_hash):
        login_throttle.register_failure(normalized, ip)
        raise ApiError("Correo o contraseña incorrectos.", 401)

    if not user.is_active:
        raise ApiError("Tu usuario está inactivo. Contacta al administrador.", 403)

    if user.store_id is not None:
        store = db.get(Store, user.store_id)
        if store is None or store.deleted_at is not None or not store.is_active:
            others = assigned_stores(db, user)
            if not others:
                raise ApiError("La tienda asignada a tu usuario está inactiva.", 403)
            activate_store(db, user, others[0].id)

    login_throttle.reset(normalized)
    user.last_login_at = datetime.now(timezone.utc)
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.password_hash):
        raise ApiError("La contraseña actual no es correcta.", 422, {"current_password": "Contraseña incorrecta."})
    if current_password == new_password:
        raise ApiError("La nueva contraseña debe ser diferente a la actual.", 422)
    user.password_hash = hash_password(new_password)
