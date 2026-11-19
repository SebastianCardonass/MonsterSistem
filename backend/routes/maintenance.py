"""Endpoints de mantenimientos, técnicos y tipos de reparación."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import maintenance_service
from utils.auth import get_current_user, login_required
from utils.permissions import require_permission
from utils.query import query_flag, query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

maintenance_bp = Blueprint("maintenance", __name__, url_prefix="/api/maintenance")
technicians_bp = Blueprint("technicians", __name__, url_prefix="/api/technicians")
repair_types_bp = Blueprint("repair_types", __name__, url_prefix="/api/repair-types")


# ---------------------------------------------------------------------------
# Mantenimientos
# ---------------------------------------------------------------------------
@maintenance_bp.get("/options")
@login_required
def options():
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    return ok(maintenance_service.get_maintenance_options(db, actor, query_int("store_id")))


@maintenance_bp.get("")
@login_required
def list_orders():
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    limit = query_int("limit") or 200
    return ok(
        maintenance_service.list_maintenance(
            db,
            actor,
            store_id=query_int("store_id"),
            status=query_text("status"),
            search=query_text("search"),
            overdue=query_flag("overdue", False),
            origin=query_text("origin") or None,
            limit=max(1, min(limit, 500)),
        )
    )


@maintenance_bp.post("")
@login_required
def create_order():
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    order = maintenance_service.create_maintenance(db, actor, get_json_object())
    db.commit()
    return ok(order, status=201)


@maintenance_bp.get("/pending-repairs")
@login_required
def list_pending_repairs():
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    return ok(
        maintenance_service.list_pending_repairs(
            db, actor, store_id=query_int("store_id")
        )
    )


@maintenance_bp.post("/pending-repairs/<int:device_id>/clear")
@login_required
def clear_pending_repair(device_id: int):
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    device = maintenance_service.clear_pending_repair(db, actor, device_id)
    db.commit()
    return ok(device)


@maintenance_bp.get("/<int:order_id>")
@login_required
def get_order(order_id: int):
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    return ok(maintenance_service.get_maintenance(db, actor, order_id))


@maintenance_bp.post("/<int:order_id>/return")
@login_required
def return_order(order_id: int):
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    order = maintenance_service.return_maintenance(db, actor, order_id, get_json_object())
    db.commit()
    return ok(order)


@maintenance_bp.post("/<int:order_id>/cancel")
@login_required
def cancel_order(order_id: int):
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    order = maintenance_service.cancel_maintenance(db, actor, order_id, get_json_object())
    db.commit()
    return ok(order)


@maintenance_bp.post("/<int:order_id>/contact")
@login_required
def contact_order(order_id: int):
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    order = maintenance_service.contact_maintenance(db, actor, order_id, get_json_object())
    db.commit()
    return ok(order)


@maintenance_bp.post("/<int:order_id>/postpone")
@login_required
def postpone_order(order_id: int):
    actor = get_current_user()
    require_permission(actor, "maintenance")
    db = get_db()
    order = maintenance_service.postpone_maintenance(db, actor, order_id, get_json_object())
    db.commit()
    return ok(order)


# ---------------------------------------------------------------------------
# Técnicos
# ---------------------------------------------------------------------------
@technicians_bp.get("")
@login_required
def list_technicians():
    actor = get_current_user()
    require_permission(actor, "technicians")
    db = get_db()
    return ok(
        maintenance_service.list_technicians(
            db,
            actor,
            store_id=query_int("store_id"),
            include_inactive=query_flag("include_inactive", False),
            search=query_text("search"),
        )
    )


@technicians_bp.post("")
@login_required
def create_technician():
    actor = get_current_user()
    require_permission(actor, "technicians")
    db = get_db()
    technician = maintenance_service.create_technician(db, actor, get_json_object())
    db.commit()
    return ok(technician, status=201)


@technicians_bp.put("/<int:technician_id>")
@login_required
def update_technician(technician_id: int):
    actor = get_current_user()
    require_permission(actor, "technicians")
    db = get_db()
    technician = maintenance_service.update_technician(db, actor, technician_id, get_json_object())
    db.commit()
    return ok(technician)


@technicians_bp.delete("/<int:technician_id>")
@login_required
def delete_technician(technician_id: int):
    actor = get_current_user()
    require_permission(actor, "technicians")
    db = get_db()
    maintenance_service.delete_technician(db, actor, technician_id)
    db.commit()
    return ok({"deleted": True, "id": technician_id})


# ---------------------------------------------------------------------------
# Tipos de reparación
# ---------------------------------------------------------------------------
@repair_types_bp.get("")
@login_required
def list_repair_types():
    actor = get_current_user()
    require_permission(actor, "repair_types")
    db = get_db()
    return ok(
        maintenance_service.list_repair_types(
            db,
            include_inactive=query_flag("include_inactive", False),
            search=query_text("search"),
        )
    )


@repair_types_bp.post("")
@login_required
def create_repair_type():
    actor = get_current_user()
    require_permission(actor, "repair_types")
    db = get_db()
    repair_type = maintenance_service.create_repair_type(db, actor, get_json_object())
    db.commit()
    return ok(repair_type, status=201)


@repair_types_bp.put("/<int:repair_type_id>")
@login_required
def update_repair_type(repair_type_id: int):
    actor = get_current_user()
    require_permission(actor, "repair_types")
    db = get_db()
    repair_type = maintenance_service.update_repair_type(db, actor, repair_type_id, get_json_object())
    db.commit()
    return ok(repair_type)


@repair_types_bp.delete("/<int:repair_type_id>")
@login_required
def delete_repair_type(repair_type_id: int):
    actor = get_current_user()
    require_permission(actor, "repair_types")
    db = get_db()
    maintenance_service.delete_repair_type(db, actor, repair_type_id)
    db.commit()
    return ok({"deleted": True, "id": repair_type_id})
