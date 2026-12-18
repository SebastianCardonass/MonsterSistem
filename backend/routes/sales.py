"""Endpoints de ventas: punto de venta, historial y anulaciones."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import sales_service, telegram_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

sales_bp = Blueprint("sales", __name__, url_prefix="/api/sales")


def _require_sales(actor) -> None:
    require_permission(actor, "sales")


@sales_bp.get("/options")
@login_required
def options():
    actor = get_current_user()
    _require_sales(actor)
    db = get_db()
    return ok(sales_service.get_sale_options(
        db, actor, store_id=query_int("store_id"),
        kind=query_text("kind") or "all", search=query_text("search"),
        page=query_int("page") or 1, page_size=query_int("page_size"),
    ))


@sales_bp.get("/scan")
@login_required
def scan():
    actor = get_current_user()
    _require_sales(actor)
    db = get_db()
    return ok(
        sales_service.scan_for_sale(
            db,
            actor,
            query_text("code") or "",
            store_id=query_int("store_id"),
        )
    )


@sales_bp.get("")
@login_required
def list_sales():
    actor = get_current_user()
    _require_sales(actor)
    db = get_db()
    limit = query_int("limit") or 200
    return ok(
        sales_service.list_sales(
            db,
            actor,
            store_id=query_int("store_id"),
            search=query_text("search"),
            status=query_text("status"),
            payment_method=query_text("payment_method"),
            date_from=query_text("date_from"),
            date_to=query_text("date_to"),
            limit=max(1, min(limit, 500)),
        )
    )


@sales_bp.post("")
@login_required
def create_sale():
    actor = get_current_user()
    _require_sales(actor)
    db = get_db()
    sale = sales_service.create_sale(db, actor, get_json_object())
    db.commit()
    telegram_service.notify_sale(db, sale)
    return ok(sale, status=201)


@sales_bp.get("/<int:sale_id>")
@login_required
def get_sale(sale_id: int):
    actor = get_current_user()
    _require_sales(actor)
    db = get_db()
    return ok(sales_service.get_sale(db, actor, sale_id))


@sales_bp.post("/<int:sale_id>/cancel")
@login_required
def cancel_sale(sale_id: int):
    actor = get_current_user()
    require_permission(actor, "sales_cancel")
    db = get_db()
    sale = sales_service.cancel_sale(db, actor, sale_id, get_json_object())
    db.commit()
    telegram_service.notify_sale_cancelled(db, sale)
    return ok(sale)
