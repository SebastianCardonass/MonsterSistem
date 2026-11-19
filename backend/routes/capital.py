"""Endpoints del plante (capital de trabajo) y de los gastos personales."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import capital_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

capital_bp = Blueprint("capital", __name__, url_prefix="/api/capital")


def _require_plante(actor) -> None:
    require_permission(actor, "inventory")


@capital_bp.get("/position")
@login_required
def position():
    actor = get_current_user()
    _require_plante(actor)
    db = get_db()
    return ok(
        capital_service.position(
            db,
            actor,
            store_id=query_int("store_id"),
            capital_type=query_text("capital_type"),
        )
    )


@capital_bp.post("/base")
@login_required
def fix_base():
    actor = get_current_user()
    _require_plante(actor)
    db = get_db()
    row = capital_service.fix_base(db, actor, get_json_object())
    db.commit()
    return ok(row)


@capital_bp.get("/movements")
@login_required
def list_movements():
    actor = get_current_user()
    _require_plante(actor)
    db = get_db()
    limit = query_int("limit") or 200
    return ok(
        capital_service.list_movements(
            db,
            actor,
            store_id=query_int("store_id"),
            capital_type=query_text("capital_type"),
            limit=max(1, min(limit, 500)),
        )
    )


@capital_bp.post("/movements")
@login_required
def create_movement():
    actor = get_current_user()
    _require_plante(actor)
    db = get_db()
    row = capital_service.create_movement(db, actor, get_json_object())
    db.commit()
    return ok(row)


@capital_bp.delete("/movements/<int:movement_id>")
@login_required
def delete_movement(movement_id: int):
    actor = get_current_user()
    _require_plante(actor)
    db = get_db()
    row = capital_service.delete_movement(db, actor, movement_id)
    db.commit()
    return ok(row)


@capital_bp.get("/personal-expenses")
@login_required
def list_personal_expenses():
    actor = get_current_user()
    db = get_db()
    admin = actor.role in ("administrador", "superadministrador")
    limit = query_int("limit") or 200
    return ok(
        capital_service.list_personal_expenses(
            db,
            actor,
            store_id=query_int("store_id"),
            only_own=not admin,
            limit=max(1, min(limit, 500)),
        )
    )


@capital_bp.post("/personal-expenses")
@login_required
def create_personal_expense():
    actor = get_current_user()
    db = get_db()
    row = capital_service.create_personal_expense(db, actor, get_json_object())
    db.commit()
    return ok(row)


@capital_bp.delete("/personal-expenses/<int:expense_id>")
@login_required
def delete_personal_expense(expense_id: int):
    actor = get_current_user()
    db = get_db()
    row = capital_service.delete_personal_expense(db, actor, expense_id)
    db.commit()
    return ok(row)


@capital_bp.post("/personal-expenses/<int:expense_id>/payments")
@login_required
def create_expense_payment(expense_id: int):
    actor = get_current_user()
    db = get_db()
    res = capital_service.create_expense_payment(db, actor, expense_id, get_json_object())
    db.commit()
    return ok(res, 201)


@capital_bp.get("/personal-expenses/<int:expense_id>/payments")
@login_required
def list_expense_payments(expense_id: int):
    actor = get_current_user()
    db = get_db()
    return ok(capital_service.list_expense_payments(db, actor, expense_id))


@capital_bp.delete("/personal-expenses/<int:expense_id>/payments/<int:payment_id>")
@login_required
def delete_expense_payment(expense_id: int, payment_id: int):
    actor = get_current_user()
    db = get_db()
    res = capital_service.delete_expense_payment(db, actor, expense_id, payment_id)
    db.commit()
    return ok(res)
