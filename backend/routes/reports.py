"""Endpoints de reportes y exportaciones."""

from __future__ import annotations

from flask import Blueprint, make_response

from database import get_db
from services import report_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.permissions import has_permission, require_permission
from utils.query import query_int, query_text
from utils.responses import ok

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


def _require_reports(actor) -> None:
    require_permission(actor, "reports")


def _report_kwargs():
    return {
        "store_id": query_int("store_id"),
        "date_from": query_text("date_from"),
        "date_to": query_text("date_to"),
    }


@reports_bp.get("/sales")
@login_required
def sales_report():
    actor = get_current_user()
    _require_reports(actor)
    db = get_db()
    kwargs = _report_kwargs()
    return ok(
        report_service.sales_report(
            db, actor, group_by=(query_text("group_by") or "day"), **kwargs
        )
    )


@reports_bp.get("/inventory")
@login_required
def inventory_report():
    actor = get_current_user()
    _require_reports(actor)
    db = get_db()
    return ok(report_service.inventory_report(db, actor, **_report_kwargs()))


@reports_bp.get("/purchases")
@login_required
def purchases_report():
    actor = get_current_user()
    _require_reports(actor)
    db = get_db()
    return ok(report_service.purchases_report(db, actor, **_report_kwargs()))


@reports_bp.get("/maintenance")
@login_required
def maintenance_report():
    actor = get_current_user()
    _require_reports(actor)
    db = get_db()
    return ok(report_service.maintenance_report(db, actor, **_report_kwargs()))


@reports_bp.get("/loans")
@login_required
def loans_report():
    actor = get_current_user()
    _require_reports(actor)
    db = get_db()
    return ok(report_service.loans_report(db, actor, **_report_kwargs()))


@reports_bp.get("/cash")
@login_required
def cash_report():
    actor = get_current_user()
    _require_reports(actor)
    db = get_db()
    return ok(report_service.cash_report(db, actor, **_report_kwargs()))


@reports_bp.get("/personal-expenses")
@login_required
def personal_expenses_report():
    actor = get_current_user()
    if not (has_permission(actor, "reports") or getattr(actor, "can_personal_expenses", False)):
        raise ApiError("No tienes permisos para consultar gastos personales.", 403)
    db = get_db()
    affects_val = query_text("affects_plante")
    affects_bool = None
    if affects_val in ("true", "1"):
        affects_bool = True
    elif affects_val in ("false", "0"):
        affects_bool = False

    return ok(
        report_service.personal_expenses_report(
            db,
            actor,
            store_id=query_int("store_id"),
            date_from=query_text("date_from"),
            date_to=query_text("date_to"),
            user_id=query_int("user_id"),
            affects_plante=affects_bool,
        )
    )


@reports_bp.get("/export")
@login_required
def export_report():
    actor = get_current_user()
    report_name = query_text("report") or ""
    if report_name == "personal_expenses":
        if not (has_permission(actor, "reports") or getattr(actor, "can_personal_expenses", False)):
            raise ApiError("No tienes permisos para exportar gastos personales.", 403)
    else:
        _require_reports(actor)
    db = get_db()
    content, mimetype, filename = report_service.export_report(
        db,
        actor,
        report=report_name,
        file_format=(query_text("format") or "xlsx"),
        store_id=query_int("store_id"),
        date_from=query_text("date_from"),
        date_to=query_text("date_to"),
        group_by=(query_text("group_by") or "day"),
    )
    response = make_response(content)
    response.headers["Content-Type"] = mimetype
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response
