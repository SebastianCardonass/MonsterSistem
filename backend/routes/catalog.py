"""Endpoints del catálogo: categorías y productos."""

from __future__ import annotations

from flask import Blueprint

from database import get_db
from services import catalog_service
from utils.auth import get_current_user, login_required
from utils.errors import ApiError
from utils.permissions import require_any_permission, require_permission
from utils.query import query_flag, query_int, query_text
from utils.responses import ok
from utils.validations import get_json_object

catalog_bp = Blueprint("catalog", __name__, url_prefix="/api/catalog")


# ---------------------------------------------------------------------------
# Categorías
# ---------------------------------------------------------------------------
@catalog_bp.get("/categories")
@login_required
def list_categories():
    actor = get_current_user()
    require_any_permission(actor, "catalog", "inventory_view", "purchases_used", "labels")
    db = get_db()
    categories = catalog_service.list_categories(
        db,
        include_inactive=query_flag("include_inactive", False),
        search=query_text("search"),
    )
    return ok(categories)


@catalog_bp.post("/categories")
@login_required
def create_category():
    actor = get_current_user()
    require_permission(actor, "catalog")
    if actor.role == "vendedor":
        raise ApiError("Los vendedores no pueden gestionar categorías.", 403)
    db = get_db()
    category = catalog_service.create_category(db, actor, get_json_object())
    db.commit()
    return ok(category, status=201)


@catalog_bp.get("/categories/<int:category_id>")
@login_required
def get_category(category_id: int):
    require_permission(get_current_user(), "catalog")
    db = get_db()
    category = catalog_service.get_category(db, category_id)
    return ok(catalog_service.get_category_payload(db, category))


@catalog_bp.put("/categories/<int:category_id>")
@login_required
def update_category(category_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    if actor.role == "vendedor":
        raise ApiError("Los vendedores no pueden gestionar categorías.", 403)
    db = get_db()
    category = catalog_service.get_category(db, category_id)
    payload = catalog_service.update_category(db, actor, category, get_json_object())
    db.commit()
    return ok(payload)


@catalog_bp.delete("/categories/<int:category_id>")
@login_required
def delete_category(category_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    if actor.role == "vendedor":
        raise ApiError("Los vendedores no pueden gestionar categorías.", 403)
    db = get_db()
    category = catalog_service.get_category(db, category_id)
    catalog_service.delete_category(db, actor, category)
    db.commit()
    return ok({"message": "Categoría eliminada correctamente."})


# ---------------------------------------------------------------------------
# Productos
# ---------------------------------------------------------------------------
@catalog_bp.get("/products")
@login_required
def list_products():
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    products = catalog_service.list_products(
        db,
        actor,
        store_id=query_int("store_id"),
        category_id=query_int("category_id"),
        search=query_text("search"),
        include_inactive=query_flag("include_inactive", False),
        low_stock=query_flag("low_stock", False),
    )
    return ok(products)


@catalog_bp.post("/products")
@login_required
def create_product():
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    product = catalog_service.create_product(db, actor, get_json_object())
    db.commit()
    return ok(product, status=201)


@catalog_bp.get("/products/<int:product_id>")
@login_required
def get_product(product_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    product = catalog_service.get_product(db, product_id)
    return ok(catalog_service.get_product_payload(db, product, actor))


@catalog_bp.put("/products/<int:product_id>")
@login_required
def update_product(product_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    db = get_db()
    product = catalog_service.get_product(db, product_id)
    payload = catalog_service.update_product(db, actor, product, get_json_object())
    db.commit()
    return ok(payload)


@catalog_bp.delete("/products/<int:product_id>")
@login_required
def delete_product(product_id: int):
    actor = get_current_user()
    require_permission(actor, "catalog")
    if actor.role == "vendedor":
        raise ApiError("Los vendedores no pueden eliminar productos.", 403)
    db = get_db()
    product = catalog_service.get_product(db, product_id)
    catalog_service.delete_product(db, actor, product)
    db.commit()
    return ok({"message": "Producto eliminado correctamente."})
