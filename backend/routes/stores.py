"""Endpoints de tiendas."""

from __future__ import annotations

from flask import Blueprint, request

from database import get_db
from services import store_reset_service, store_service
from utils.auth import get_current_user, login_required, roles_required
from utils.permissions import ensure_store_access
from utils.responses import ok
from utils.serializers import serialize_store
from utils.validations import get_json_object, parse_bool

stores_bp = Blueprint("stores", __name__, url_prefix="/api/stores")


@stores_bp.get("")
@login_required
def list_stores():
    db = get_db()
    user = get_current_user()
    include_inactive = parse_bool(request.args.get("include_inactive"), False)
    stores = store_service.list_stores(db, user, include_inactive=include_inactive)
    return ok([serialize_store(store) for store in stores])


@stores_bp.get("/<int:store_id>")
@login_required
def get_store(store_id: int):
    db = get_db()
    user = get_current_user()
    ensure_store_access(user, store_id)
    store = store_service.get_store(db, store_id)
    return ok(serialize_store(store))


@stores_bp.post("")
@roles_required("superadministrador")
def create_store():
    db = get_db()
    user = get_current_user()
    data = get_json_object()
    store = store_service.create_store(db, user, data)
    db.commit()
    db.refresh(store)
    return ok(serialize_store(store), status=201)


@stores_bp.put("/<int:store_id>")
@roles_required("superadministrador")
def update_store(store_id: int):
    db = get_db()
    user = get_current_user()
    store = store_service.get_store(db, store_id)
    data = get_json_object()
    store_service.update_store(db, user, store, data)
    db.commit()
    db.refresh(store)
    return ok(serialize_store(store))


@stores_bp.delete("/<int:store_id>")
@roles_required("superadministrador")
def delete_store(store_id: int):
    db = get_db()
    user = get_current_user()
    store = store_service.get_store(db, store_id)
    store_service.delete_store(db, user, store)
    db.commit()
    return ok({"message": "Tienda eliminada correctamente."})


@stores_bp.get("/<int:store_id>/reset-preview")
@roles_required("superadministrador")
def reset_store_preview(store_id: int):
    db = get_db()
    store = store_service.get_store(db, store_id)
    return ok(store_reset_service.preview(db, store))


@stores_bp.post("/<int:store_id>/reset")
@roles_required("superadministrador")
def reset_store(store_id: int):
    db = get_db()
    user = get_current_user()
    store = store_service.get_store(db, store_id)
    data = get_json_object()
    result = store_reset_service.reset_store(
        db, user, store, confirmations=data.get("confirmations")
    )
    db.commit()
    return ok(result)
