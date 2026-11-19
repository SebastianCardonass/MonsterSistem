"""Endpoints de usuarios."""

from __future__ import annotations

from flask import Blueprint, request

from database import get_db
from services import user_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.responses import ok
from utils.serializers import serialize_user
from utils.validations import get_json_object, parse_bool, require_text, validate_password

users_bp = Blueprint("users", __name__, url_prefix="/api/users")


def _query_int(name: str):
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ApiError(f"El parámetro {name} debe ser numérico.", 400) from exc


@users_bp.get("")
@login_required
def list_users():
    db = get_db()
    actor = get_current_user()
    users = user_service.list_users(
        db,
        actor,
        store_id=_query_int("store_id"),
        role=request.args.get("role") or None,
        search=request.args.get("search") or None,
        include_inactive=parse_bool(request.args.get("include_inactive"), False),
    )
    return ok([serialize_user(db, user) for user in users])


@users_bp.get("/<int:user_id>")
@login_required
def get_user(user_id: int):
    db = get_db()
    actor = get_current_user()
    target = user_service.get_user(db, user_id)
    if actor.role == "administrador" and (target.store_id != actor.store_id or target.role != "vendedor"):
        raise ApiError("No tienes acceso a este usuario.", 403)
    if actor.role == "vendedor" and target.id != actor.id:
        raise ApiError("No tienes acceso a este usuario.", 403)
    return ok(serialize_user(db, target))


@users_bp.post("")
@login_required
def create_user():
    db = get_db()
    actor = get_current_user()
    data = get_json_object()
    user = user_service.create_user(db, actor, data)
    db.commit()
    db.refresh(user)
    return ok(serialize_user(db, user), status=201)


@users_bp.put("/<int:user_id>")
@login_required
def update_user(user_id: int):
    db = get_db()
    actor = get_current_user()
    target = user_service.get_user(db, user_id)
    data = get_json_object()
    user_service.update_user(db, actor, target, data)
    db.commit()
    db.refresh(target)
    return ok(serialize_user(db, target))


@users_bp.post("/<int:user_id>/reset-password")
@login_required
def reset_password(user_id: int):
    db = get_db()
    actor = get_current_user()
    target = user_service.get_user(db, user_id)
    data = get_json_object()
    new_password = validate_password(str(data.get("new_password", "")), field="new_password")
    user_service.reset_password(db, actor, target, new_password)
    db.commit()
    return ok({"message": "Contraseña restablecida correctamente."})


@users_bp.delete("/<int:user_id>")
@login_required
def delete_user(user_id: int):
    db = get_db()
    actor = get_current_user()
    target = user_service.get_user(db, user_id)
    user_service.delete_user(db, actor, target)
    db.commit()
    return ok({"message": "Usuario eliminado correctamente."})
