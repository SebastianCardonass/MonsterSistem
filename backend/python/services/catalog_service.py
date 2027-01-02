"""Catálogo: categorías, productos, precios y stock inicial."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from models import (
    Category,
    CatalogProduct,
    Device,
    StockLevel,
    StockMovement,
    Store,
    User,
)
from services import code_service
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.permissions import parse_skip_expense
from utils.serializers import serialize_category, serialize_product
from utils.validations import (
    CATEGORY_CONTROL_TYPES,
    optional_text,
    parse_bool,
    parse_optional_int,
    require_int,
    require_text,
    to_money,
    validate_attributes,
    validate_barcode,
    validate_choice,
    validate_sku,
)


# ---------------------------------------------------------------------------
# Categorías
# ---------------------------------------------------------------------------
def _category_counts(db: Session, category_id: int) -> tuple[int, int]:
    products = _counts_by_category(db, CatalogProduct, [category_id])
    devices = _counts_by_category(db, Device, [category_id])
    return products.get(category_id, 0), devices.get(category_id, 0)


def _counts_by_category(db: Session, model, category_ids: Sequence[int]) -> dict[int, int]:
    rows = db.execute(
        select(model.category_id, func.count())
        .where(model.category_id.in_(category_ids), model.deleted_at.is_(None))
        .group_by(model.category_id)
    ).all()
    return dict(rows)


def list_categories(
    db: Session,
    *,
    include_inactive: bool = False,
    search: Optional[str] = None,
) -> list[dict]:
    stmt = select(Category).where(Category.deleted_at.is_(None))
    if not include_inactive:
        stmt = stmt.where(Category.is_active.is_(True))
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Category.name).like(like),
                func.lower(func.coalesce(Category.description, "")).like(like),
            )
        )
    categories = db.scalars(stmt.order_by(Category.name)).all()
    if not categories:
        return []
    category_ids = [category.id for category in categories]
    products = _counts_by_category(db, CatalogProduct, category_ids)
    devices = _counts_by_category(db, Device, category_ids)
    return [
        serialize_category(
            category,
            product_count=products.get(category.id, 0),
            device_count=devices.get(category.id, 0),
        )
        for category in categories
    ]


def get_category(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None or category.deleted_at is not None:
        raise ApiError("La categoría no existe.", 404)
    return category


def _get_active_category(db: Session, category_id: Any) -> Category:
    category = get_category(db, require_int({"category_id": category_id}, "category_id", "La categoría"))
    if not category.is_active:
        raise ApiError(
            "La categoría seleccionada está inactiva.",
            422,
            {"category_id": "Categoría inactiva."},
        )
    return category


def _assert_unique_category_name(db: Session, name: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(Category.id).where(
        func.lower(Category.name) == name.lower(),
        Category.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(Category.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError("Ya existe una categoría con ese nombre.", 409, {"name": "Nombre duplicado."})


def _category_payload(db: Session, category: Category) -> dict:
    product_count, device_count = _category_counts(db, category.id)
    return serialize_category(
        category,
        product_count=product_count,
        device_count=device_count,
    )


def get_category_payload(db: Session, category: Category) -> dict:
    return _category_payload(db, category)


def create_category(db: Session, actor: User, data: dict[str, Any]) -> dict:
    name = require_text(data, "name", "El nombre de la categoría", 2, 100)
    description = optional_text(data, "description", "La descripción", 1000)
    control_type = validate_choice(
        str(data.get("control_type", "")),
        CATEGORY_CONTROL_TYPES,
        "El tipo de control",
        "control_type",
    )
    _assert_unique_category_name(db, name)

    category = Category(
        name=name,
        description=description,
        control_type=control_type,
        allows_used=parse_bool(data.get("allows_used"), False),
        has_battery=parse_bool(data.get("has_battery"), False),
        has_memory=parse_bool(data.get("has_memory"), False),
        is_active=parse_bool(data.get("is_active"), True),
    )
    db.add(category)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_category",
        entity_type="category",
        entity_id=category.id,
        details={"name": name, "control_type": control_type},
    )
    return _category_payload(db, category)


def update_category(db: Session, actor: User, category: Category, data: dict[str, Any]) -> dict:
    if "name" in data:
        name = require_text(data, "name", "El nombre de la categoría", 2, 100)
        _assert_unique_category_name(db, name, exclude_id=category.id)
        category.name = name
    if "description" in data:
        category.description = optional_text(data, "description", "La descripción", 1000)
    if "control_type" in data:
        control_type = validate_choice(
            str(data.get("control_type", "")),
            CATEGORY_CONTROL_TYPES,
            "El tipo de control",
            "control_type",
        )
        product_count, device_count = _category_counts(db, category.id)
        if control_type != category.control_type and (product_count or device_count):
            raise ApiError(
                "No puedes cambiar el tipo de control de una categoría que ya tiene productos o dispositivos.",
                409,
            )
        category.control_type = control_type
    if "allows_used" in data:
        category.allows_used = parse_bool(data.get("allows_used"), category.allows_used)
    if "has_battery" in data:
        category.has_battery = parse_bool(data.get("has_battery"), category.has_battery)
    if "has_memory" in data:
        category.has_memory = parse_bool(data.get("has_memory"), category.has_memory)
    if "is_active" in data:
        category.is_active = parse_bool(data.get("is_active"), category.is_active)

    log_audit(
        db,
        user=actor,
        action="update_category",
        entity_type="category",
        entity_id=category.id,
        details={"name": category.name},
    )
    return _category_payload(db, category)


def delete_category(db: Session, actor: User, category: Category) -> None:
    product_count, device_count = _category_counts(db, category.id)
    if product_count or device_count:
        raise ApiError(
            "No puedes eliminar una categoría que todavía tiene productos o dispositivos. "
            "Desactívala o muévelos primero.",
            409,
        )
    category.is_active = False
    category.deleted_at = datetime.now(timezone.utc)
    log_audit(
        db,
        user=actor,
        action="delete_category",
        entity_type="category",
        entity_id=category.id,
        details={"name": category.name},
    )


# ---------------------------------------------------------------------------
# Productos
# ---------------------------------------------------------------------------
def _assert_unique_sku(db: Session, sku: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(CatalogProduct.id).where(
        func.upper(CatalogProduct.sku) == sku.upper(),
        CatalogProduct.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(CatalogProduct.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError("Ya existe un producto con ese SKU.", 409, {"sku": "SKU duplicado."})


def _assert_unique_barcode(db: Session, barcode: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(CatalogProduct.id).where(
        CatalogProduct.barcode == barcode,
        CatalogProduct.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(CatalogProduct.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError(
            "Ya existe un producto con ese código de barras.",
            409,
            {"barcode": "Código de barras duplicado."},
        )


def _stock_for_product(db: Session, product_id: int, store_id: Optional[int]) -> tuple[int, Optional[dict], bool]:
    stmt = select(StockLevel).where(StockLevel.catalog_product_id == product_id)
    if store_id is not None:
        stmt = stmt.where(StockLevel.store_id == store_id)
        level = db.scalars(stmt).first()
        if level is None:
            return 0, {"store_id": store_id, "quantity": 0, "min_quantity": 0}, False
        low = bool(level.quantity <= level.min_quantity and level.min_quantity > 0)
        return (
            int(level.quantity),
            {
                "store_id": level.store_id,
                "quantity": level.quantity,
                "min_quantity": level.min_quantity,
            },
            low,
        )

    rows = db.execute(
        select(StockLevel.quantity, StockLevel.min_quantity).where(
            StockLevel.catalog_product_id == product_id
        )
    ).all()
    total = int(sum(row.quantity for row in rows))
    low = any(row.quantity <= row.min_quantity and row.min_quantity > 0 for row in rows)
    return total, None, low


def _product_payload(db: Session, product: CatalogProduct, store_id: Optional[int]) -> dict:
    category = db.get(Category, product.category_id)
    total, stock, low = _stock_for_product(db, product.id, store_id)
    return serialize_product(
        product,
        category=category,
        stock_total=total,
        stock=stock,
        low_stock=low,
    )


def list_products(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    category_id: Optional[int] = None,
    search: Optional[str] = None,
    include_inactive: bool = False,
    low_stock: bool = False,
) -> list[dict]:
    if actor.role == "superadministrador":
        scope_store = int(store_id) if store_id not in (None, "") else None
    else:
        if store_id not in (None, "") and int(store_id) != int(actor.store_id or 0):
            raise ApiError("No tienes acceso a datos de otra tienda.", 403)
        scope_store = actor.store_id

    stock_join = StockLevel.catalog_product_id == CatalogProduct.id
    if scope_store is not None:
        stock_join = stock_join & (StockLevel.store_id == scope_store)
    low_level = (StockLevel.min_quantity > 0) & (StockLevel.quantity <= StockLevel.min_quantity)
    is_low = func.coalesce(func.bool_or(low_level), False)
    stmt = (
        select(
            CatalogProduct, Category,
            func.coalesce(func.sum(StockLevel.quantity), 0),
            func.coalesce(func.max(StockLevel.min_quantity), 0),
            is_low,
        )
        .outerjoin(Category, Category.id == CatalogProduct.category_id)
        .outerjoin(StockLevel, stock_join)
        .where(CatalogProduct.deleted_at.is_(None))
        .group_by(CatalogProduct.id, Category.id)
    )
    if not include_inactive:
        stmt = stmt.where(CatalogProduct.is_active.is_(True))
    if category_id:
        stmt = stmt.where(CatalogProduct.category_id == category_id)
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(CatalogProduct.name).like(like),
                func.lower(func.coalesce(CatalogProduct.brand, "")).like(like),
                func.lower(CatalogProduct.sku).like(like),
                func.lower(CatalogProduct.barcode).like(like),
            )
        )
    if low_stock:
        stmt = stmt.having(is_low)

    rows = db.execute(stmt.order_by(CatalogProduct.name, CatalogProduct.id)).all()
    products = []
    for product, category, quantity, minimum, low in rows:
        stock = None
        if scope_store is not None:
            stock = {"store_id": scope_store, "quantity": quantity, "min_quantity": minimum}
        products.append(serialize_product(
            product, category=category, stock_total=quantity, low_stock=low,
            stock=stock,
        ))
    return products


def get_product(db: Session, product_id: int) -> CatalogProduct:
    product = db.get(CatalogProduct, product_id)
    if product is None or product.deleted_at is not None:
        raise ApiError("El producto no existe.", 404)
    return product


def get_product_payload(db: Session, product: CatalogProduct, actor: User) -> dict:
    store_id = actor.store_id if actor.role != "superadministrador" else None
    return _product_payload(db, product, store_id)


def _create_stock_rows(db: Session, product: CatalogProduct) -> None:
    store_ids = db.scalars(
        select(Store.id).where(Store.deleted_at.is_(None))
    ).all()
    for store_id in store_ids:
        db.add(
            StockLevel(
                store_id=store_id,
                catalog_product_id=product.id,
                quantity=0,
                min_quantity=0,
            )
        )


def create_product(db: Session, actor: User, data: dict[str, Any]) -> dict:
    category = _get_active_category(db, data.get("category_id"))
    name = require_text(data, "name", "El nombre del producto", 2, 150)
    brand = optional_text(data, "brand", "La marca", 80)
    raw_sku = str(data.get("sku") or "").strip()
    raw_barcode = str(data.get("barcode") or "").strip()
    sku = validate_sku(raw_sku) if raw_sku else None
    barcode = validate_barcode(raw_barcode) if raw_barcode else None
    suggested_price = to_money(data.get("suggested_price", 0), "El precio de venta")
    cost = to_money(data.get("cost", 0), "El costo")
    attributes = validate_attributes(data.get("attributes"))

    if sku:
        _assert_unique_sku(db, sku)
    if barcode:
        _assert_unique_barcode(db, barcode)

    initial_stock = parse_optional_int(data.get("initial_stock", 0), "initial_stock", 0, 100000) or 0
    min_quantity = parse_optional_int(data.get("min_quantity", 0), "min_quantity", 0, 100000) or 0
    skip_expense = parse_skip_expense(actor, data)
    stock_store_id = None
    if initial_stock or min_quantity:
        stock_store_id = resolve_store_for_actor(
            db,
            actor,
            data.get("stock_store_id"),
            required=actor.role == "superadministrador",
            active=True,
        )
        skip_expense = skip_expense or db.get(Store, stock_store_id).inventory_without_expense

    product = CatalogProduct(
        category_id=category.id,
        name=name,
        brand=brand,
        sku=sku,
        barcode=barcode,
        suggested_price=suggested_price,
        cost=cost,
        attributes=attributes,
        is_active=parse_bool(data.get("is_active"), True),
    )
    db.add(product)
    db.flush()
    if not product.sku or not product.barcode:
        code_service.assign_product_codes(db, product)
        db.flush()
    _create_stock_rows(db, product)
    db.flush()

    if stock_store_id is not None:
        level = db.scalars(
            select(StockLevel).where(
                StockLevel.store_id == stock_store_id,
                StockLevel.catalog_product_id == product.id,
            )
        ).first()
        if level is None:
            level = StockLevel(
                store_id=stock_store_id,
                catalog_product_id=product.id,
                quantity=0,
                min_quantity=0,
            )
            db.add(level)
            db.flush()
        level.quantity = initial_stock
        level.min_quantity = min_quantity
        if initial_stock > 0:
            db.add(
                StockMovement(
                    store_id=stock_store_id,
                    catalog_product_id=product.id,
                    movement_type="ajuste" if skip_expense else "entrada",
                    quantity=initial_stock,
                    unit_cost=cost,
                    reason=(
                        "Inventario montado sin gasto" if skip_expense
                        else "Carga inicial de producto"
                    ),
                    reference_type="product",
                    reference_id=product.id,
                    user_id=actor.id,
                )
            )

    log_audit(
        db,
        user=actor,
        action="create_product",
        entity_type="catalog_product",
        entity_id=product.id,
        details={"sku": product.sku, "barcode": product.barcode},
    )
    return _product_payload(db, product, stock_store_id)


def update_product(
    db: Session,
    actor: User,
    product: CatalogProduct,
    data: dict[str, Any],
) -> dict:
    if "category_id" in data:
        category = _get_active_category(db, data.get("category_id"))
        product.category_id = category.id
    if "name" in data:
        product.name = require_text(data, "name", "El nombre del producto", 2, 150)
    if "brand" in data:
        product.brand = optional_text(data, "brand", "La marca", 80)
    if "sku" in data:
        raw_sku = str(data.get("sku") or "").strip()
        if raw_sku:
            sku = validate_sku(raw_sku)
            _assert_unique_sku(db, sku, exclude_id=product.id)
            product.sku = sku
        elif not product.sku:
            product.sku = code_service.next_sku(db, "product")
    if "barcode" in data:
        raw_barcode = str(data.get("barcode") or "").strip()
        if raw_barcode:
            barcode = validate_barcode(raw_barcode)
            _assert_unique_barcode(db, barcode, exclude_id=product.id)
            product.barcode = barcode
        elif not product.barcode:
            product.barcode = code_service.next_barcode(db)
    if "suggested_price" in data:
        product.suggested_price = to_money(data.get("suggested_price"), "El precio de venta")
    if "cost" in data:
        product.cost = to_money(data.get("cost"), "El costo")
    if "attributes" in data:
        product.attributes = validate_attributes(data.get("attributes"))
    if "is_active" in data:
        product.is_active = parse_bool(data.get("is_active"), product.is_active)

    log_audit(
        db,
        user=actor,
        action="update_product",
        entity_type="catalog_product",
        entity_id=product.id,
        details={"sku": product.sku, "name": product.name},
    )
    store_id = actor.store_id if actor.role != "superadministrador" else None
    return _product_payload(db, product, store_id)


def delete_product(db: Session, actor: User, product: CatalogProduct) -> None:
    total = db.execute(
        select(func.coalesce(func.sum(StockLevel.quantity), 0)).where(
            StockLevel.catalog_product_id == product.id
        )
    ).scalar_one()
    if int(total) > 0:
        raise ApiError(
            "No puedes eliminar un producto con existencias. Ajusta el inventario a cero primero.",
            409,
        )
    product.is_active = False
    product.deleted_at = datetime.now(timezone.utc)
    log_audit(
        db,
        user=actor,
        action="delete_product",
        entity_type="catalog_product",
        entity_id=product.id,
        details={"sku": product.sku, "name": product.name},
    )
