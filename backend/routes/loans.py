"""Endpoints de préstamos entre tiendas y a personas."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import loan_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_any_permission, require_permission
from utils.query import query_flag, query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

loans_bp = Blueprint("loans", __name__, url_prefix="/api/loans")


def _require_read(actor) -> None:
    require_any_permission(actor, "loans", "loans_request")


@loans_bp.get("/options")
@login_required
def options():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(loan_service.get_loan_options(db, actor, query_int("store_id")))


@loans_bp.get("/scan")
@login_required
def scan():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(
        loan_service.scan_for_loan(
            db,
            actor,
            query_text("code") or "",
            store_id=query_int("store_id"),
        )
    )


@loans_bp.get("")
@login_required
def list_loans():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    limit = query_int("limit") or 200
    return ok(
        loan_service.list_loans(
            db,
            actor,
            store_id=query_int("store_id"),
            status=query_text("status"),
            loan_type=query_text("loan_type"),
            search=query_text("search"),
            overdue=query_flag("overdue", False),
            limit=max(1, min(limit, 500)),
        )
    )


@loans_bp.post("")
@login_required
def create_loan():
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    loan = loan_service.create_loan(db, actor, get_json_object())
    db.commit()
    return ok(loan, status=201)


@loans_bp.get("/<int:loan_id>")
@login_required
def get_loan(loan_id: int):
    actor = get_current_user()
    _require_read(actor)
    db = get_db()
    return ok(loan_service.get_loan(db, actor, loan_id))


@loans_bp.post("/<int:loan_id>/confirm")
@login_required
def confirm_loan(loan_id: int):
    actor = get_current_user()
    require_permission(actor, "loans")
    db = get_db()
    loan = loan_service.confirm_loan(db, actor, loan_id)
    db.commit()
    return ok(loan)


@loans_bp.post("/<int:loan_id>/return")
@login_required
def return_loan(loan_id: int):
    actor = get_current_user()
    require_permission(actor, "loans")
    db = get_db()
    loan = loan_service.return_loan(db, actor, loan_id)
    db.commit()
    return ok(loan)


@loans_bp.post("/<int:loan_id>/pay")
@login_required
def pay_loan(loan_id: int):
    actor = get_current_user()
    require_any_permission(actor, "loans", "sales")
    db = get_db()
    loan = loan_service.pay_loan(db, actor, loan_id, get_json_object())
    db.commit()
    return ok(loan)


@loans_bp.post("/<int:loan_id>/cancel")
@login_required
def cancel_loan(loan_id: int):
    actor = get_current_user()
    require_permission(actor, "loans")
    db = get_db()
    loan = loan_service.cancel_loan(db, actor, loan_id, get_json_object())
    db.commit()
    return ok(loan)
