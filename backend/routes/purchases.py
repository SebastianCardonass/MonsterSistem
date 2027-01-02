"""Endpoints de personas y compras de equipos usados."""

from __future__ import annotations

from flask import Blueprint, request

from database import get_db
from services import purchase_service, telegram_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_any_permission, require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.serializers import serialize_person
from utils.validations import get_json_object

people_bp = Blueprint("people", __name__, url_prefix="/api/people")
purchases_bp = Blueprint("purchases", __name__, url_prefix="/api/purchases")


def _require_read(actor) -> None:
    require_any_permission(actor, "purchases", "purchases_used")


def _require_people_read(actor) -> None:
    """Personas también se consultan/crean al registrar préstamos, deudas o ingresar equipos en inventario."""
    require_any_permission(actor, "purchases", "purchases_used", "loans_request", "debts", "suppliers", "inventory")


# ---------------------------------------------------------------------------
# Personas
# ---------------------------------------------------------------------------
@people_bp.get("")
@login_required
def list_people():
    actor = get_current_user()
    _require_people_read(actor)
    db = get_db()
    limit = query_int("limit") or 100
    is_supplier_raw = request.args.get("is_supplier")
    is_supplier = None
    if is_supplier_raw is not None:
        is_supplier = is_supplier_raw.lower() in ("1", "true", "t", "yes")

    is_customer_raw = request.args.get("is_customer")
    is_customer = None
    if is_customer_raw is not None:
        is_customer = is_customer_raw.lower() in ("1", "true", "t", "yes")

    people = purchase_service.list_people(
        db,
        actor,
        store_id=query_int("store_id"),
        search=query_text("search"),
        limit=max(1, min(limit, 500)),
        is_supplier=is_supplier,
        is_customer=is_customer,
    )
    return ok([serialize_person(person) for person in people])


@people_bp.post("")
@login_required
def create_person():
    actor = get_current_user()
    _require_people_read(actor)
    db = get_db()
    person = purchase_service.create_person(db, actor, get_json_object())
    db.commit()
    return ok(serialize_person(person), status=201)


@people_bp.get("/<int:person_id>")
@login_required
def get_person(person_id: int):
    actor = get_current_user()
    _require_people_read(actor)
    db = get_db()
    return ok(serialize_person(purchase_service.get_person_for_actor(db, actor, person_id)))


@people_bp.put("/<int:person_id>")
@login_required
def update_person(person_id: int):
    actor = get_current_user()
    require_any_permission(actor, "purchases", "debts", "suppliers")
    db = get_db()
    person = purchase_service.get_person_for_actor(db, actor, person_id)
    purchase_service.update_person(db, actor, person, get_json_object())
    db.commit()
    return ok(serialize_person(person))


@people_bp.delete("/<int:person_id>")
@login_required
def delete_person(person_id: int):
    actor = get_current_user()
    require_any_permission(actor, "purchases", "debts", "suppliers")
    db = get_db()
    person = purchase_service.get_person_for_actor(db, actor, person_id)
    purchase_service.delete_person(db, actor, person)
    db.commit()
    return ok({"deleted": True, "id": person_id})


# ---------------------------------------------------------------------------
# Compras de usados
# ---------------------------------------------------------------------------
@purchases_bp.get("/used")
@login_required
def list_used():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    limit = query_int("limit") or 100
    purchases = purchase_service.list_used_purchases(
        db,
        actor,
        store_id=query_int("store_id"),
        search=query_text("search"),
        limit=max(1, min(limit, 300)),
    )
    return ok(purchases)


@purchases_bp.post("/used")
@login_required
def create_used():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    purchase = purchase_service.create_used_purchase(db, actor, get_json_object())
    db.commit()
    telegram_service.notify_used_purchase(db, purchase)
    return ok(purchase, status=201)


@purchases_bp.get("/used/<int:purchase_id>")
@login_required
def get_used(purchase_id: int):
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(purchase_service.get_used_purchase(db, actor, purchase_id))
