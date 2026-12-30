"""Endpoints de caja: apertura, movimientos, cierre y reapertura."""

from __future__ import annotations

from flask import Blueprint, make_response

from database import get_db
from services import cash_service, closing_report_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_any_permission, require_permission
from utils.query import query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

cash_bp = Blueprint("cash", __name__, url_prefix="/api/cash")


def _require_cash(actor) -> None:
    require_permission(actor, "cash")


@cash_bp.get("/status")
@login_required
def status():
    """Estado de la caja del día para el punto de venta (solo lectura)."""
    actor = get_current_user()
    require_any_permission(actor, "cash", "sales")
    db = get_db()
    snapshot = cash_service.get_current(
        db, actor, query_int("store_id"), business_date=query_text("business_date")
    )
    return ok(
        {
            "store_id": snapshot["store"]["id"],
            "store_name": snapshot["store"]["name"],
            "business_date": snapshot["business_date"],
            "is_open": snapshot["is_open"],
            "is_closed": bool(snapshot["closing"] and snapshot["closing"]["status"] == "cerrada"),
            "can_open": snapshot["can_open"],
            "expected_cash": snapshot["totals"]["expected_cash"],
        }
    )


@cash_bp.get("/current")
@login_required
def current():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    return ok(
        cash_service.get_current(
            db,
            actor,
            store_id=query_int("store_id"),
            business_date=query_text("business_date"),
        )
    )


@cash_bp.get("/movements")
@login_required
def list_movements():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    limit = query_int("limit") or 300
    return ok(
        cash_service.list_movements(
            db,
            actor,
            store_id=query_int("store_id"),
            date_from=query_text("date_from"),
            date_to=query_text("date_to"),
            limit=max(1, min(limit, 500)),
        )
    )


@cash_bp.get("/closings")
@login_required
def list_closings():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    limit = query_int("limit") or 100
    return ok(
        cash_service.list_closings(
            db,
            actor,
            store_id=query_int("store_id"),
            date_from=query_text("date_from"),
            date_to=query_text("date_to"),
            limit=max(1, min(limit, 500)),
        )
    )


@cash_bp.get("/daily-closings")
@login_required
def daily_closings():
    """Estado del cierre de una fecha en cada tienda visible (solo lectura)."""
    actor = get_current_user()
    require_any_permission(actor, "cash", "reports")
    return ok(
        closing_report_service.daily_closings(
            get_db(), actor, query_int("store_id"), query_text("business_date")
        )
    )


@cash_bp.get("/closing.pdf")
@login_required
def closing_pdf():
    actor = get_current_user()
    require_any_permission(actor, "cash", "reports")
    content, filename = closing_report_service.build_closing_pdf(
        get_db(), actor, query_int("store_id"), query_text("business_date")
    )
    response = make_response(content)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["Cache-Control"] = "no-store"
    return response


@cash_bp.post("/open")
@login_required
def open_cash():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    payload = cash_service.open_cash(db, actor, get_json_object())
    db.commit()
    return ok(payload, status=201)


@cash_bp.post("/movements")
@login_required
def create_movement():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    payload = cash_service.create_movement(db, actor, get_json_object())
    db.commit()
    return ok(payload, status=201)


@cash_bp.post("/close")
@login_required
def close_cash():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    payload = cash_service.close_cash(db, actor, get_json_object())
    db.commit()
    return ok(payload)


@cash_bp.post("/reopen")
@login_required
def reopen_cash():
    actor = get_current_user()
    _require_cash(actor)
    db = get_db()
    payload = cash_service.reopen_cash(db, actor, get_json_object())
    db.commit()
    return ok(payload)
