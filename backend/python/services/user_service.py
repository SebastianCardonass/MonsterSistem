"""Lógica de usuarios, roles y aislamiento por tienda."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from models import Store, User, UserStore
from utils.audit import log_audit
from utils.auth import hash_password
from utils.errors import ApiError
from utils.permissions import can_delete_devices
from utils.store_access import extra_store_ids, in_store
from utils.validations import (
    optional_text,
    parse_bool,
    require_text,
    validate_email,
    validate_password,
    validate_phone,
    validate_role,
)


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def list_users(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    role: Optional[str] = None,
    search: Optional[str] = None,
    include_inactive: bool = False,
) -> list[User]:
    stmt = select(User).where(User.deleted_at.is_(None))

    if actor.role == "superadministrador":
        if store_id is not None:
            stmt = stmt.where(in_store(store_id))
        if role:
            stmt = stmt.where(User.role == role)
    elif actor.role == "administrador":
        stmt = stmt.where(User.store_id == actor.store_id, User.role == "vendedor")
    else:
        raise ApiError("No tienes permisos para gestionar usuarios.", 403)

    if not include_inactive:
        stmt = stmt.where(User.is_active.is_(True))
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            func.lower(User.full_name).like(like) | func.lower(User.email).like(like)
        )

    return list(db.scalars(stmt.order_by(User.full_name)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise ApiError("El usuario no existe.", 404)
    return user


def _assert_can_manage(actor: User, target: User) -> None:
    if actor.role == "superadministrador":
        return
    if actor.role != "administrador":
        raise ApiError("No tienes permisos para gestionar usuarios.", 403)
    if target.store_id != actor.store_id or target.role != "vendedor":
        raise ApiError("Solo puedes gestionar vendedores de tu propia tienda.", 403)


def _save_delete_permission(actor: User, target: User, data: dict[str, Any]) -> None:
    """Permiso para borrar equipos: solo lo cambia el superadministrador."""
    if "can_delete_devices" in data:
        wanted = parse_bool(data.get("can_delete_devices"), False)
        if actor.role != "superadministrador":
            if wanted != can_delete_devices(target):
                raise ApiError(
                    "Solo el superadministrador puede decidir quién borra equipos.", 403
                )
        else:
            target.can_delete_devices = wanted
    if target.role != "administrador":
        target.can_delete_devices = False


def _active_superadmins(db: Session, exclude_id: Optional[int] = None) -> int:
    stmt = select(func.count(User.id)).where(
        User.role == "superadministrador",
        User.deleted_at.is_(None),
        User.is_active.is_(True),
    )
    if exclude_id:
        stmt = stmt.where(User.id != exclude_id)
    return int(db.execute(stmt).scalar_one())


def _assert_email_free(db: Session, email: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(User.id).where(
        func.lower(User.email) == email.lower(),
        User.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(User.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError("Ya existe un usuario con ese correo.", 409, {"email": "Correo ya registrado."})


def _validate_store(db: Session, store_id: Optional[int]) -> Store:
    if store_id is None:
        raise ApiError("La tienda es obligatoria para este rol.", 422, {"store_id": "Selecciona una tienda."})
    store = db.get(Store, store_id)
    if store is None or store.deleted_at is not None:
        raise ApiError("La tienda seleccionada no existe.", 422, {"store_id": "Tienda no válida."})
    if not store.is_active:
        raise ApiError("La tienda seleccionada está inactiva.", 422, {"store_id": "Tienda inactiva."})
    return store


def _save_extra_stores(db: Session, user: User, raw: Any) -> None:
    """Guarda las tiendas adicionales; solo las tiene un administrador."""
    wanted: set[int] = set()
    if user.role == "administrador":
        if not isinstance(raw, list):
            raise ApiError("La lista de tiendas no es válida.", 422, {"extra_store_ids": "Lista no válida."})
        try:
            wanted = {int(value) for value in raw}
        except (TypeError, ValueError) as exc:
            raise ApiError("La lista de tiendas no es válida.", 422, {"extra_store_ids": "Lista no válida."}) from exc
        wanted.discard(int(user.home_store_id))
        # Una tienda que ya tenía puede estar inactiva; una nueva, no.
        for store_id in wanted - set(extra_store_ids(db, user)):
            _validate_store(db, store_id)
    db.execute(delete(UserStore).where(UserStore.user_id == user.id))
    db.add_all(UserStore(user_id=user.id, store_id=store_id) for store_id in sorted(wanted))
    db.flush()


# ---------------------------------------------------------------------------
# Crear
# ---------------------------------------------------------------------------
def create_user(db: Session, actor: User, data: dict[str, Any]) -> User:
    if actor.role not in ("superadministrador", "administrador"):
        raise ApiError("No tienes permisos para crear usuarios.", 403)

    full_name = require_text(data, "full_name", "El nombre completo", 3, 150)
    email = validate_email(str(data.get("email", "")))
    password = validate_password(str(data.get("password", "")))
    phone = validate_phone(optional_text(data, "phone", "El teléfono", 30))

    if actor.role == "administrador":
        role = "vendedor"
        store_id = actor.store_id
    else:
        role = validate_role(str(data.get("role", "")))
        raw_store = data.get("store_id")
        store_id = int(raw_store) if raw_store not in (None, "") else None

    if role == "superadministrador":
        store_id = None
    else:
        _validate_store(db, store_id)

    _assert_email_free(db, email)

    user = User(
        store_id=store_id,
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        phone=phone,
        is_active=True,
        can_personal_expenses=parse_bool(data.get("can_personal_expenses"), False),
    )
    _save_delete_permission(actor, user, data)
    db.add(user)
    db.flush()
    if actor.role == "superadministrador" and data.get("extra_store_ids"):
        _save_extra_stores(db, user, data["extra_store_ids"])

    log_audit(
        db,
        user=actor,
        action="create_user",
        entity_type="user",
        entity_id=user.id,
        store_id=user.store_id,
        details={"email": email, "role": role, "extra_store_ids": extra_store_ids(db, user)},
    )
    return user


# ---------------------------------------------------------------------------
# Actualizar
# ---------------------------------------------------------------------------
def update_user(db: Session, actor: User, target: User, data: dict[str, Any]) -> User:
    _assert_can_manage(actor, target)

    is_self = actor.id == target.id
    new_role = target.role
    new_store_id = target.store_id

    if actor.role == "superadministrador":
        if "role" in data:
            new_role = validate_role(str(data.get("role", "")))
        if "store_id" in data:
            raw_store = data.get("store_id")
            new_store_id = int(raw_store) if raw_store not in (None, "") else None

        if new_role == "superadministrador":
            new_store_id = None
        else:
            _validate_store(db, new_store_id)

        if is_self and new_role != target.role:
            raise ApiError("No puedes cambiar tu propio rol.", 400)

        if target.role == "superadministrador" and (new_role != "superadministrador" or parse_bool(data.get("is_active"), target.is_active) is False):
            if _active_superadmins(db, exclude_id=target.id) == 0:
                raise ApiError("Debe existir al menos un superadministrador activo.", 409)

        target.role = new_role
        target.store_id = new_store_id
        if new_role != "administrador":
            _save_extra_stores(db, target, [])
        elif "extra_store_ids" in data:
            _save_extra_stores(db, target, data["extra_store_ids"])

    elif actor.role == "administrador":
        if data.get("extra_store_ids"):
            raise ApiError("Solo el superadministrador puede asignar varias tiendas.", 403)
        if "role" in data and str(data.get("role")) != "vendedor":
            raise ApiError("Solo puedes gestionar vendedores.", 403)
        if "store_id" in data and data.get("store_id") not in (None, "", str(actor.store_id)):
            raise ApiError("No puedes mover usuarios a otra tienda.", 403)

    if "full_name" in data:
        target.full_name = require_text(data, "full_name", "El nombre completo", 3, 150)

    if "email" in data:
        email = validate_email(str(data.get("email", "")))
        _assert_email_free(db, email, exclude_id=target.id)
        target.email = email

    if "phone" in data:
        target.phone = validate_phone(optional_text(data, "phone", "El teléfono", 30))

    if "is_active" in data:
        active = parse_bool(data.get("is_active"), target.is_active)
        if is_self and not active:
            raise ApiError("No puedes desactivar tu propio usuario.", 400)
        if target.role == "superadministrador" and not active:
            if _active_superadmins(db, exclude_id=target.id) == 0:
                raise ApiError("Debe existir al menos un superadministrador activo.", 409)
        target.is_active = active

    if "can_personal_expenses" in data:
        target.can_personal_expenses = parse_bool(
            data.get("can_personal_expenses"), target.can_personal_expenses
        )
    _save_delete_permission(actor, target, data)

    log_audit(
        db,
        user=actor,
        action="update_user",
        entity_type="user",
        entity_id=target.id,
        store_id=target.store_id,
        details={key: str(value) for key, value in data.items() if key != "password"},
    )
    return target


# ---------------------------------------------------------------------------
# Contraseña / eliminación
# ---------------------------------------------------------------------------
def reset_password(db: Session, actor: User, target: User, new_password: str) -> None:
    _assert_can_manage(actor, target)
    target.password_hash = hash_password(validate_password(new_password))
    log_audit(
        db,
        user=actor,
        action="reset_password",
        entity_type="user",
        entity_id=target.id,
        store_id=target.store_id,
        details={"email": target.email},
    )


def delete_user(db: Session, actor: User, target: User) -> None:
    _assert_can_manage(actor, target)

    if actor.id == target.id:
        raise ApiError("No puedes eliminar tu propio usuario.", 400)

    if target.role == "superadministrador":
        if _active_superadmins(db, exclude_id=target.id) == 0:
            raise ApiError("Debe existir al menos un superadministrador activo.", 409)

    from datetime import datetime, timezone

    target.is_active = False
    target.deleted_at = datetime.now(timezone.utc)

    log_audit(
        db,
        user=actor,
        action="delete_user",
        entity_type="user",
        entity_id=target.id,
        store_id=target.store_id,
        details={"email": target.email, "role": target.role},
    )
