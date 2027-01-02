"""Inventario: stock por cantidad, dispositivos serializados y escaneo."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from models import (
    Category,
    CatalogProduct,
    Debt,
    Device,
    DeviceEvent,
    Purchase,
    RepairType,
    StockLevel,
    StockMovement,
    Store,
    User,
    WarrantyClaim,
)
from services import (
    capital_service,
    cash_service,
    code_service,
    debt_service,
    device_photo_service,
    purchase_service,
)
from services.catalog_service import get_category, get_product
from services.device_identity import (
    assert_reactivable,
    category_kind,
    find_device_by_serial,
    is_generated_serial,
    normalize_generated_serial,
    reactivate_device,
    resolve_serial,
    serial_label,
)
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.permissions import can_delete_devices, parse_skip_expense
from utils.serializers import (
    serialize_device,
    serialize_product,
    serialize_stock_level,
    serialize_stock_movement,
)
from utils.validations import (
    DEVICE_CONDITIONS,
    SIM_TYPES,
    optional_text,
    parse_bool,
    parse_device_warnings,
    parse_optional_int,
    require_int,
    require_text,
    to_decimal,
    to_money,
    validate_choice,
)


def _parse_screen(value: Any) -> Optional[Decimal]:
    if value in (None, ""):
        return None
    number = to_decimal(value, "La pantalla", minimum=0.1)
    if number > 40:
        raise ApiError(
            "El tamaño de pantalla no es válido.",
            422,
            {"screen_inches": "Usa un valor entre 0.1 y 40 pulgadas."},
        )
    return Decimal(str(number))


def _parse_sim_type(category: Category, raw: Any) -> Optional[str]:
    if raw in (None, ""):
        return None
    value = validate_choice(str(raw), SIM_TYPES, "El tipo de SIM", "sim_type")
    return value if category_kind(category) == "phone" else None


def _parse_warnings(category: Category, raw: Any) -> list[str]:
    """Los avisos (cámara, pantalla, batería, Face ID) solo aplican a teléfonos."""
    warnings = parse_device_warnings(raw)
    return warnings if category is not None and category_kind(category) == "phone" else []


def _category_or_404(db: Session, category_id: int) -> Category:
    return get_category(db, category_id)


def _mask_costs(actor: User, payload):
    """El vendedor no ve costos de compra ni márgenes."""
    if actor.role != "vendedor":
        return payload
    if isinstance(payload, list):
        return [_mask_costs(actor, item) for item in payload]
    if isinstance(payload, dict):
        masked = dict(payload)
        for key in ("cost", "purchase_price", "unit_cost"):
            masked.pop(key, None)
        return masked
    return payload


def list_stock(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    category_id: Optional[int] = None,
    search: Optional[str] = None,
    low_stock: bool = False,
    include_zero: bool = True,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = (
        select(StockLevel, CatalogProduct, Category, Store)
        .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
        .join(Category, Category.id == CatalogProduct.category_id)
        .join(Store, Store.id == StockLevel.store_id)
        .where(
            CatalogProduct.deleted_at.is_(None),
            CatalogProduct.is_active.is_(True),
        )
    )
    if scope_store is not None:
        stmt = stmt.where(StockLevel.store_id == scope_store)
    if category_id:
        stmt = stmt.where(StockLevel.catalog_product_id == CatalogProduct.id)
        stmt = stmt.where(CatalogProduct.category_id == category_id)
    if not include_zero:
        stmt = stmt.where(StockLevel.quantity > 0)
    if low_stock:
        stmt = stmt.where(
            StockLevel.min_quantity > 0,
            StockLevel.quantity <= StockLevel.min_quantity,
        )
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
    rows = db.execute(stmt.order_by(Store.name, CatalogProduct.name)).all()
    return _mask_costs(
        actor,
        [
            serialize_stock_level(level, product, category, store)
            for level, product, category, store in rows
        ],
    )


def list_movements(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    product_id: Optional[int] = None,
    limit: int = 100,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = (
        select(StockMovement, CatalogProduct, Store, User)
        .join(CatalogProduct, CatalogProduct.id == StockMovement.catalog_product_id)
        .join(Store, Store.id == StockMovement.store_id)
        .outerjoin(User, User.id == StockMovement.user_id)
    )
    if scope_store is not None:
        stmt = stmt.where(StockMovement.store_id == scope_store)
    if product_id:
        stmt = stmt.where(StockMovement.catalog_product_id == product_id)
    rows = db.execute(
        stmt.order_by(StockMovement.created_at.desc(), StockMovement.id.desc()).limit(limit)
    ).all()
    return _mask_costs(
        actor,
        [
            serialize_stock_movement(movement, product, store, user)
            for movement, product, store, user in rows
        ],
    )


def _get_locked_level(
    db: Session,
    *,
    store_id: int,
    product_id: int,
) -> Optional[StockLevel]:
    return db.scalars(
        select(StockLevel)
        .where(
            StockLevel.store_id == store_id,
            StockLevel.catalog_product_id == product_id,
        )
        .with_for_update()
    ).first()


def adjust_stock(db: Session, actor: User, data: dict[str, Any]) -> dict:
    product = get_product(db, require_int(data, "catalog_product_id", "El producto"))
    store_id = resolve_store_for_actor(
        db,
        actor,
        data.get("store_id"),
        required=True,
        active=True,
    )
    store = db.get(Store, store_id)
    category = _category_or_404(db, product.category_id)

    movement_type = validate_choice(
        str(data.get("movement_type", "")),
        ("entrada", "salida", "ajuste"),
        "El tipo de movimiento",
        "movement_type",
    )
    skip_expense = parse_skip_expense(actor, data) or store.inventory_without_expense
    quantity = require_int(
        data,
        "quantity",
        "La cantidad",
        minimum=0 if movement_type == "ajuste" else 1,
        maximum=100000,
    )
    reason = require_text(data, "reason", "El motivo", 3, 300)
    unit_cost = None
    if data.get("unit_cost") not in (None, ""):
        unit_cost = to_money(data.get("unit_cost"), "El costo unitario")

    level = _get_locked_level(db, store_id=store_id, product_id=product.id)
    if level is None:
        level = StockLevel(
            store_id=store_id,
            catalog_product_id=product.id,
            quantity=0,
            min_quantity=0,
        )
        db.add(level)
        db.flush()

    current = int(level.quantity)
    if movement_type == "entrada":
        delta = quantity
    elif movement_type == "salida":
        delta = -quantity
    else:
        delta = quantity - current

    if delta == 0:
        raise ApiError("El movimiento no cambia la existencia actual.", 409)
    new_quantity = current + delta
    if new_quantity < 0:
        raise ApiError(
            "La salida supera la existencia disponible.",
            409,
            {"quantity": f"Disponible: {current}."},
        )

    if "min_quantity" in data:
        level.min_quantity = parse_optional_int(
            data.get("min_quantity"), "min_quantity", 0, 100000
        ) or 0
    level.quantity = new_quantity
    if skip_expense and movement_type == "entrada":
        # Solo las entradas se descuentan del plante; un ajuste suma lo mismo.
        movement_type = "ajuste"

    db.add(
        StockMovement(
            store_id=store_id,
            catalog_product_id=product.id,
            movement_type=movement_type,
            quantity=delta,
            unit_cost=unit_cost,
            reason=reason,
            reference_type="manual",
            user_id=actor.id,
        )
    )
    log_audit(
        db,
        user=actor,
        action="adjust_stock",
        entity_type="stock_level",
        entity_id=level.id,
        store_id=store_id,
        details={
            "product_id": product.id,
            "movement_type": movement_type,
            "delta": delta,
            "new_quantity": new_quantity,
        },
    )
    return serialize_stock_level(level, product, category, store)


def update_min_stock(db: Session, actor: User, data: dict[str, Any]) -> dict:
    product = get_product(db, require_int(data, "catalog_product_id", "El producto"))
    store_id = resolve_store_for_actor(
        db,
        actor,
        data.get("store_id"),
        required=True,
        active=True,
    )
    store = db.get(Store, store_id)
    category = _category_or_404(db, product.category_id)
    min_quantity = require_int(data, "min_quantity", "El mínimo", minimum=0, maximum=100000)

    level = _get_locked_level(db, store_id=store_id, product_id=product.id)
    if level is None:
        level = StockLevel(
            store_id=store_id,
            catalog_product_id=product.id,
            quantity=0,
            min_quantity=0,
        )
        db.add(level)
        db.flush()
    level.min_quantity = min_quantity
    log_audit(
        db,
        user=actor,
        action="update_min_stock",
        entity_type="stock_level",
        entity_id=level.id,
        store_id=store_id,
        details={"product_id": product.id, "min_quantity": min_quantity},
    )
    return serialize_stock_level(level, product, category, store)


def get_summary(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id)

    stock_stmt = select(
        func.coalesce(func.sum(StockLevel.quantity), 0),
        func.count(func.distinct(StockLevel.catalog_product_id)),
    ).where(StockLevel.quantity >= 0)
    if scope_store is not None:
        stock_stmt = stock_stmt.where(StockLevel.store_id == scope_store)
    stock_units, product_count = db.execute(stock_stmt).one()

    low_stmt = select(func.count(StockLevel.id)).where(
        StockLevel.min_quantity > 0,
        StockLevel.quantity <= StockLevel.min_quantity,
    )
    if scope_store is not None:
        low_stmt = low_stmt.where(StockLevel.store_id == scope_store)
    low_stock = db.execute(low_stmt).scalar_one()

    device_stmt = select(Device.status, func.count(Device.id)).where(
        Device.deleted_at.is_(None)
    )
    if scope_store is not None:
        device_stmt = device_stmt.where(Device.store_id == scope_store)
    status_rows = db.execute(device_stmt.group_by(Device.status)).all()
    devices_by_status = {status: int(count) for status, count in status_rows}
    devices_total = sum(devices_by_status.values())

    purchase_stmt = select(func.count(Purchase.id)).where(
        Purchase.purchase_type == "usado",
        Purchase.deleted_at.is_(None),
    )
    if scope_store is not None:
        purchase_stmt = purchase_stmt.where(Purchase.store_id == scope_store)
    used_purchases = db.execute(purchase_stmt).scalar_one()

    pending_stmt = select(func.count(Device.id)).where(
        Device.cost_pending.is_(True), Device.deleted_at.is_(None)
    )
    if scope_store is not None:
        pending_stmt = pending_stmt.where(Device.store_id == scope_store)

    return {
        "store_id": scope_store,
        "cost_pending_devices": int(db.execute(pending_stmt).scalar_one() or 0),
        "stock_units": int(stock_units or 0),
        "product_count": int(product_count or 0),
        "low_stock_products": int(low_stock or 0),
        "devices_total": devices_total,
        "devices_in_stock": int(devices_by_status.get("en_stock", 0)),
        "devices_by_status": devices_by_status,
        "used_purchases": int(used_purchases or 0),
    }


# ---------------------------------------------------------------------------
# Posición de inventario, caja y cuentas
# ---------------------------------------------------------------------------
def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _phone_category_ids(db: Session) -> list[int]:
    """Ids de categorías de teléfono (el nombre manda, como en el resto del sistema)."""
    categories = db.scalars(select(Category).where(Category.deleted_at.is_(None))).all()
    return [int(category.id) for category in categories if category_kind(category) == "phone"]


def _device_debt_balances(db: Session, device_ids: list[int]) -> dict[int, Decimal]:
    """Saldo pendiente real por dispositivo, contando solo deudas vigentes."""
    if not device_ids:
        return {}
    rows = db.execute(
        select(Debt.device_id, func.sum(Debt.balance))
        .where(
            Debt.deleted_at.is_(None),
            Debt.balance > 0,
            Debt.device_id.in_(device_ids),
        )
        .group_by(Debt.device_id)
    ).all()
    return {int(device_id): _money(total) for device_id, total in rows}


def _phones_position(db: Session, scope_store: Optional[int]) -> dict:
    filters = [Device.deleted_at.is_(None), Device.status.in_(("en_stock", "apartado"))]
    if scope_store is not None:
        filters.append(Device.store_id == scope_store)

    phone_ids = _phone_category_ids(db)
    empty = {
        "units": 0,
        "cost": 0.0,
        "paid_units": 0,
        "paid_cost": 0.0,
        "debt_units": 0,
        "debt_cost": 0.0,
        "debt_owed": 0.0,
        "undefined_units": 0,
    }
    if not phone_ids:
        return empty

    rows = db.execute(
        select(Device.id, Device.purchase_price, Device.debt_pending).where(
            Device.category_id.in_(phone_ids), *filters
        )
    ).all()
    balances = _device_debt_balances(db, [int(row.id) for row in rows])

    cost = Decimal("0")
    paid_cost = Decimal("0")
    debt_cost = Decimal("0")
    debt_owed = Decimal("0")
    paid_units = debt_units = undefined_units = 0
    for row in rows:
        price = _money(row.purchase_price)
        cost += price
        balance = balances.get(int(row.id))
        if row.debt_pending or (balance is not None and balance > 0):
            debt_units += 1
            debt_cost += price
            debt_owed += balance or Decimal("0")
            if row.debt_pending:
                undefined_units += 1
        else:
            paid_units += 1
            paid_cost += price

    return {
        "units": len(rows),
        "cost": float(cost),
        "paid_units": paid_units,
        "paid_cost": float(paid_cost),
        "debt_units": debt_units,
        "debt_cost": float(debt_cost),
        "debt_owed": float(debt_owed),
        "undefined_units": undefined_units,
    }


def get_position(
    db: Session, actor: User, *, store_id: Optional[int] = None, include_capital: bool = True,
) -> dict:
    """Valor de teléfonos en stock, caja, deudas y plante de la tienda."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    result = {
        "store_id": scope_store,
        "phones": _phones_position(db, scope_store),
        "debts": debt_service.get_summary(db, actor, store_id=store_id),
    }
    if include_capital:
        plante = capital_service.position(db, actor, store_id=store_id)
        result["cash"] = {
            "available": plante["drawer_cash"],
            "stores": plante["stores"],
            "open_stores": plante["drawer_open_stores"],
        }
        result["plante"] = plante
    return result


# ---------------------------------------------------------------------------
# Dispositivos
# ---------------------------------------------------------------------------
def list_devices(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    category_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    cost_pending: bool = False,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = (
        select(Device, Category, Store, RepairType)
        .outerjoin(Category, Category.id == Device.category_id)
        .outerjoin(Store, Store.id == Device.store_id)
        .outerjoin(RepairType, RepairType.id == Device.repair_type_id)
        .where(Device.deleted_at.is_(None))
    )
    if scope_store is not None:
        stmt = stmt.where(Device.store_id == scope_store)
    if category_id:
        stmt = stmt.where(Device.category_id == category_id)
    if status:
        stmt = stmt.where(Device.status == status)
    if cost_pending:
        stmt = stmt.where(Device.cost_pending.is_(True))
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                Device.imei.like(f"%{search.strip()}%"),
                func.lower(func.coalesce(Device.serial_number, "")).like(like),
                func.lower(func.coalesce(Device.sku, "")).like(like),
                func.lower(func.coalesce(Device.barcode, "")).like(like),
                func.lower(Device.brand).like(like),
                func.lower(Device.model).like(like),
            )
        )
    rows = db.execute(
        stmt.order_by(Device.created_at.desc(), Device.id.desc()).limit(limit)
    ).all()
    return _mask_costs(actor, [
        serialize_device(db, device, related=(category, store, repair_type))
        for device, category, store, repair_type in rows
    ])


def get_device(db: Session, actor: User, device_id: int, *, include_events: bool = False) -> dict:
    device = db.get(Device, device_id)
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este dispositivo.", 403)
    return _mask_costs(actor, serialize_device(db, device, include_events=include_events))


def get_device_events(db: Session, actor: User, device_id: int) -> list[dict]:
    device = db.get(Device, device_id)
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este dispositivo.", 403)
    events = db.scalars(
        select(DeviceEvent)
        .where(DeviceEvent.device_id == device.id)
        .order_by(DeviceEvent.created_at.desc(), DeviceEvent.id.desc())
        .limit(100)
    ).all()
    from utils.serializers import serialize_device_event

    return [serialize_device_event(event) for event in events]


def lookup_device_by_imei(db: Session, actor: User, raw_code: Any) -> dict:
    value = re.sub(r"\s+", "", str(raw_code or ""))
    if not value:
        raise ApiError(
            "Escribe un IMEI o código para buscar.",
            422,
            {"imei": "Código obligatorio."},
        )
    serial = normalize_generated_serial(value) or value
    device = db.scalars(
        select(Device)
        .where(
            or_(
                Device.imei == serial,
                Device.barcode == value,
                func.upper(Device.sku) == value.upper(),
                Device.serial_number == value,
            ),
            Device.deleted_at.is_(None),
        )
        .limit(1)
    ).first()
    if device is None:
        return {"found": False, "reactivable": False, "serial_label": serial_label(serial), "device": None}
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        return {"found": False, "reactivable": False, "serial_label": serial_label(serial), "device": None}
    payload = _mask_costs(actor, serialize_device(db, device))
    return {
        "found": True,
        "reactivable": device.status == "vendido",
        "serial_label": serial_label(device.imei),
        "device": payload,
    }


def _assert_serialized_category(db: Session, category_id: Any) -> Category:
    category = get_category(db, require_int({"category_id": category_id}, "category_id", "La categoría"))
    if not category.is_active:
        raise ApiError("La categoría seleccionada está inactiva.", 422, {"category_id": "Categoría inactiva."})
    if category.control_type != "serializado":
        raise ApiError(
            "Los dispositivos solo pueden usar categorías con control serializado.",
            422,
            {"category_id": "Categoría no serializada."},
        )
    return category


def create_device(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db,
        actor,
        data.get("store_id"),
        required=True,
        active=True,
    )
    category = _assert_serialized_category(db, data.get("category_id"))
    imei = resolve_serial(db, category, data.get("imei"))
    brand = require_text(data, "brand", "La marca", 2, 80)
    model = require_text(data, "model", "El modelo", 2, 120)
    color = optional_text(data, "color", "El color", 60)
    observations = optional_text(data, "observations", "Las observaciones", 2000)
    memory_gb = parse_optional_int(data.get("memory_gb"), "memory_gb", 1, 4096)
    battery_percent = parse_optional_int(data.get("battery_percent"), "battery_percent", 0, 100)
    serial_number = optional_text(data, "serial_number", "El serial", 120)
    processor = optional_text(data, "processor", "El procesador", 120)
    ram_gb = parse_optional_int(data.get("ram_gb"), "ram_gb", 1, 4096)
    storage_gb = parse_optional_int(data.get("storage_gb"), "storage_gb", 1, 100000)
    screen_inches = _parse_screen(data.get("screen_inches"))
    condition = validate_choice(
        str(data.get("condition", "nuevo")),
        DEVICE_CONDITIONS,
        "La condición",
        "condition",
    )
    purchase_price = to_money(data.get("purchase_price", 0), "El costo de compra")
    sale_price = to_money(data.get("sale_price", 0), "El precio de venta")
    repair_pending = parse_bool(data.get("repair_pending"), False)
    repair_type_id = parse_optional_int(data.get("repair_type_id"), "repair_type_id")
    if repair_pending and repair_type_id:
        rt = db.get(RepairType, repair_type_id)
        if rt is None or rt.deleted_at is not None:
            raise ApiError("El tipo de reparación no existe.", 422, {"repair_type_id": "Tipo no válido."})
    else:
        repair_type_id = None
    sim_type = _parse_sim_type(category, data.get("sim_type"))
    warnings = _parse_warnings(category, data.get("warnings"))
    cost_pending = parse_bool(data.get("cost_pending"), False)
    skip_expense = (
        parse_skip_expense(actor, data) or db.get(Store, store_id).inventory_without_expense
    )
    debt_pending = parse_bool(data.get("debt_pending"), False)
    has_debt = parse_bool(data.get("has_debt"), False) and not debt_pending
    if not has_debt and not debt_pending:
        raw_amt = data.get("debt_amount")
        try:
            amt = float(raw_amt or 0)
        except (ValueError, TypeError):
            amt = 0.0
        if amt > 0 and (data.get("debt_creditor_name") or data.get("debt_creditor_person_id") or data.get("creditor_person_id") or data.get("supplier_id")):
            has_debt = True

    supplier_id = parse_optional_int(
        data.get("supplier_id") or data.get("debt_creditor_person_id") or data.get("creditor_person_id"),
        "supplier_id",
    )
    supplier = (
        purchase_service.person_in_store(db, supplier_id, int(store_id)) if supplier_id else None
    )
    supplier_name = (
        optional_text(data, "supplier_name", "El proveedor", 150)
        or optional_text(data, "debt_creditor_name", "El acreedor", 150)
        or optional_text(data, "creditor_name", "El acreedor", 150)
    )
    if supplier and not supplier_name:
        supplier_name = f"{supplier.first_name} {supplier.last_name}".strip()

    if cost_pending and (debt_pending or has_debt):
        raise ApiError(
            "Si el equipo tiene deuda, el costo se define en Deudas.",
            422,
            {"cost_pending": "Marca solo una de las dos opciones."},
        )
    if cost_pending:
        purchase_price = Decimal("0")
    elif debt_pending:
        # El costo de compra aún no se conoce: se deja en 1 como marcador y
        # se define junto con la deuda en el módulo Deudas. El precio de
        # venta sí se registra normalmente.
        purchase_price = to_money(1, "El costo de compra")
    elif has_debt and purchase_price <= 0 and data.get("debt_amount"):
        purchase_price = to_money(data.get("debt_amount"), "El costo de compra")

    fields = {
        "category_id": category.id,
        "supplier_id": supplier_id,
        "supplier_name": supplier_name,
        "brand": brand,
        "model": model,
        "color": color,
        "memory_gb": memory_gb,
        "battery_percent": battery_percent,
        "condition": condition,
        "observations": observations,
        "purchase_price": purchase_price,
        "sale_price": sale_price,
        "repair_pending": repair_pending,
        "repair_type_id": repair_type_id,
        "sim_type": sim_type,
        "warnings": warnings,
        "debt_pending": debt_pending,
        "skip_expense": skip_expense,
        "cost_pending": cost_pending,
        "serial_number": serial_number,
        "processor": processor,
        "ram_gb": ram_gb,
        "storage_gb": storage_gb,
        "screen_inches": screen_inches,
    }

    existing = find_device_by_serial(db, imei)
    if existing is not None:
        assert_reactivable(actor, existing, store_id)
        previous_store_id = reactivate_device(
            db,
            actor,
            existing,
            store_id=store_id,
            fields=fields,
            source="manual",
            description=(
                f"Reingreso manual al inventario: {brand} {model} ({condition})"
                + (" · reparación pendiente" if repair_pending else "")
                + (" · deuda pendiente por definir" if debt_pending else "")
                + (" · costo de compra pendiente" if cost_pending else "")
            ),
        )
        db.flush()
        code_service.assign_device_codes(db, existing)
        db.flush()
        return _mask_costs(actor, serialize_device(db, existing, include_events=False)) | {
            "reactivated": True,
            "previous_store_id": previous_store_id,
        }

    device = Device(
        imei=imei,
        created_by=actor.id,
        store_id=store_id,
        status="en_stock",
        **fields,
    )
    device_photo_service.request_photos(device)
    db.add(device)
    db.flush()
    code_service.assign_device_codes(db, device)
    db.flush()
    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=store_id,
            user_id=actor.id,
            event_type="ingreso",
            description=(
                f"Ingreso manual al inventario: {brand} {model} ({condition})"
                + (" · reparación pendiente" if repair_pending else "")
                + (" · deuda pendiente por definir" if debt_pending else "")
                + (" · costo de compra pendiente" if cost_pending else "")
            ),
            event_metadata={
                "source": "manual",
                "repair_pending": repair_pending,
                "debt_pending": debt_pending,
                "skip_expense": skip_expense,
                "generated_serial": is_generated_serial(imei),
            },
        )
    )
    log_audit(
        db,
        user=actor,
        action="create_device",
        entity_type="device",
        entity_id=device.id,
        store_id=store_id,
        details={"imei": imei, "brand": brand, "model": model},
    )
    return _mask_costs(actor, serialize_device(db, device)) | {"reactivated": False}


def _apply_pending_cost(db: Session, actor: User, device: Device, price: Decimal) -> None:
    """Fija el costo de compra que faltaba, sin perder los arreglos ya sumados."""
    device.purchase_price = price + _money(device.repair_cost)
    device.cost_pending = False
    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=device.store_id,
            user_id=actor.id,
            event_type="otro",
            description=f"Costo de compra registrado: ${price:,.0f}".replace(",", "."),
            event_metadata={"purchase_price": str(price), "cost_pending": False},
        )
    )


def set_pending_cost(db: Session, actor: User, device_id: int, data: dict[str, Any]) -> dict:
    device = db.scalars(
        select(Device).where(Device.id == device_id).with_for_update()
    ).first()
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este dispositivo.", 403)
    if not device.cost_pending:
        raise ApiError("Este equipo ya tiene costo de compra.", 409)
    price = to_money(data.get("purchase_price"), "El costo de compra", minimum=0.01)
    _apply_pending_cost(db, actor, device, price)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="set_pending_cost",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={"imei": device.imei, "purchase_price": str(price)},
    )
    return serialize_device(db, device)


def update_device(db: Session, actor: User, device_id: int, data: dict[str, Any]) -> dict:
    device = db.get(Device, device_id)
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este dispositivo.", 403)

    if "category_id" in data:
        category = _assert_serialized_category(db, data.get("category_id"))
        device.category_id = category.id
    if "brand" in data:
        device.brand = require_text(data, "brand", "La marca", 2, 80)
    if "model" in data:
        device.model = require_text(data, "model", "El modelo", 2, 120)
    if "color" in data:
        device.color = optional_text(data, "color", "El color", 60)
    if "observations" in data:
        device.observations = optional_text(data, "observations", "Las observaciones", 2000)
    if "memory_gb" in data:
        device.memory_gb = parse_optional_int(data.get("memory_gb"), "memory_gb", 1, 4096)
    if "battery_percent" in data:
        device.battery_percent = parse_optional_int(
            data.get("battery_percent"), "battery_percent", 0, 100
        )
    if "serial_number" in data:
        device.serial_number = optional_text(data, "serial_number", "El serial", 120)
    if "processor" in data:
        device.processor = optional_text(data, "processor", "El procesador", 120)
    if "ram_gb" in data:
        device.ram_gb = parse_optional_int(data.get("ram_gb"), "ram_gb", 1, 4096)
    if "storage_gb" in data:
        device.storage_gb = parse_optional_int(data.get("storage_gb"), "storage_gb", 1, 100000)
    if "screen_inches" in data:
        device.screen_inches = _parse_screen(data.get("screen_inches"))
    if "condition" in data:
        device.condition = validate_choice(
            str(data.get("condition", "")),
            DEVICE_CONDITIONS,
            "La condición",
            "condition",
        )
    if "purchase_price" in data:
        price = to_money(data.get("purchase_price"), "El costo de compra")
        if device.cost_pending:
            # Sin definir todavía: solo un costo real quita la marca.
            if price > 0 and not parse_bool(data.get("cost_pending"), False):
                _apply_pending_cost(db, actor, device, price)
        else:
            device.purchase_price = price
    if "sale_price" in data:
        device.sale_price = to_money(data.get("sale_price"), "El precio de venta")
    if "skip_expense" in data:
        if actor.role != "superadministrador":
            raise ApiError("Solo el superadministrador puede cambiar esta opción.", 403)
        device.skip_expense = parse_skip_expense(actor, data)
    if "repair_pending" in data:
        device.repair_pending = parse_bool(data.get("repair_pending"), device.repair_pending)
        if not device.repair_pending:
            device.repair_type_id = None
    if "repair_type_id" in data and device.repair_pending:
        rt_id = parse_optional_int(data.get("repair_type_id"), "repair_type_id")
        if rt_id:
            rt = db.get(RepairType, rt_id)
            if rt is None or rt.deleted_at is not None:
                raise ApiError("El tipo de reparación no existe.", 422, {"repair_type_id": "Tipo no válido."})
        device.repair_type_id = rt_id
    if "sim_type" in data:
        category = db.get(Category, device.category_id)
        device.sim_type = _parse_sim_type(category, data.get("sim_type"))
    if "warnings" in data or "category_id" in data:
        category = db.get(Category, device.category_id)
        raw_warnings = data.get("warnings") if "warnings" in data else device.warnings
        device.warnings = _parse_warnings(category, raw_warnings)
    if "debt_pending" in data:
        wanted = parse_bool(data.get("debt_pending"), device.debt_pending)
        if wanted and not device.debt_pending:
            already = db.scalars(
                select(Debt).where(
                    Debt.device_id == device.id,
                    Debt.deleted_at.is_(None),
                )
            ).first()
            if already is not None:
                raise ApiError(
                    "Este equipo ya tiene una deuda registrada.",
                    409,
                    {"debt_pending": "Gestiona la deuda desde el módulo Deudas."},
                )
        device.debt_pending = wanted
        if device.debt_pending:
            device.purchase_price = to_money(1, "El costo de compra")
            device.cost_pending = False

    log_audit(
        db,
        user=actor,
        action="update_device",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={"imei": device.imei, "updated_fields": sorted(data.keys())},
    )
    return serialize_device(db, device)


# ---------------------------------------------------------------------------
# Borrado
# ---------------------------------------------------------------------------
DELETE_KINDS = ("error_registro", "equipo_perdido")
DELETE_REASON_MIN = 20
DELETE_REASON_MIN_WORDS = 4


def _delete_reason(data: dict[str, Any]) -> str:
    reason = " ".join(str(data.get("reason") or "").split())
    if len(reason) < DELETE_REASON_MIN or len(reason.split()) < DELETE_REASON_MIN_WORDS:
        raise ApiError(
            "Explica con detalle por qué se borra el equipo "
            f"(mínimo {DELETE_REASON_MIN_WORDS} palabras y {DELETE_REASON_MIN} letras).",
            422,
            {"reason": "Descripción muy corta."},
        )
    if len(reason) > 1000:
        raise ApiError("La descripción es muy larga.", 422, {"reason": "Máximo 1000 caracteres."})
    return reason


def delete_device(db: Session, actor: User, device_id: int, data: dict[str, Any]) -> dict:
    """Saca un equipo del inventario sin perder su historial ni el motivo."""
    if not can_delete_devices(actor):
        raise ApiError(
            "No tienes permiso para borrar equipos. Lo habilita el superadministrador.", 403
        )
    device = db.scalars(
        select(Device).where(Device.id == device_id).with_for_update()
    ).first()
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este dispositivo.", 403)

    kind = validate_choice(str(data.get("kind") or ""), DELETE_KINDS, "Qué pasó", "kind")
    reason = _delete_reason(data)

    if device.status != "en_stock":
        raise ApiError(
            "Solo se puede borrar un equipo que esté en stock.",
            409,
            {"status": f"Estado actual: {device.status}."},
        )
    if _device_debt_balances(db, [int(device.id)]):
        raise ApiError(
            "Este equipo tiene una deuda con saldo. Resuélvela en Deudas antes de borrarlo.", 409
        )
    open_claim = db.scalars(
        select(WarrantyClaim.id).where(
            WarrantyClaim.device_id == device.id,
            WarrantyClaim.deleted_at.is_(None),
            WarrantyClaim.status.in_(("recibida", "en_reparacion", "lista")),
        ).limit(1)
    ).first()
    if open_claim is not None:
        raise ApiError("Este equipo tiene una garantía abierta. Ciérrala antes de borrarlo.", 409)

    device.deleted_at = datetime.now(timezone.utc)
    device.deleted_by = actor.id
    device.delete_reason = reason
    device.delete_keeps_expense = kind == "equipo_perdido"
    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=device.store_id,
            user_id=actor.id,
            event_type="otro",
            description=f"Borrado del inventario. Motivo: {reason}",
            event_metadata={"deleted": True, "kind": kind, "reason": reason},
        )
    )
    log_audit(
        db,
        user=actor,
        action="delete_device",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={
            "imei": device.imei,
            "brand": device.brand,
            "model": device.model,
            "purchase_price": str(device.purchase_price),
            "kind": kind,
            "reason": reason,
        },
    )
    db.flush()
    return {"id": device.id, "imei": device.imei}


def list_deleted_devices(
    db: Session, actor: User, *, store_id: Optional[int] = None, limit: int = 200
) -> list[dict]:
    """Equipos borrados con su motivo y quién los borró."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = (
        select(Device, Store.name, User.full_name)
        .outerjoin(Store, Store.id == Device.store_id)
        .outerjoin(User, User.id == Device.deleted_by)
        .where(Device.deleted_at.is_not(None), Device.delete_reason.is_not(None))
    )
    if scope_store is not None:
        stmt = stmt.where(Device.store_id == scope_store)
    rows = db.execute(stmt.order_by(Device.deleted_at.desc()).limit(limit)).all()
    return [
        {
            "id": device.id,
            "imei": device.imei,
            "brand": device.brand,
            "model": device.model,
            "purchase_price": float(device.purchase_price or 0),
            "store_name": store_name,
            "deleted_at": device.deleted_at.isoformat(),
            "deleted_by_name": user_name,
            "reason": device.delete_reason,
            "kind": "equipo_perdido" if device.delete_keeps_expense else "error_registro",
        }
        for device, store_name, user_name in rows
    ]


# ---------------------------------------------------------------------------
# Escaneo
# ---------------------------------------------------------------------------
def scan_code(
    db: Session,
    actor: User,
    code: str,
    *,
    store_id: Optional[int] = None,
) -> dict:
    value = (code or "").strip()
    if not value:
        raise ApiError("Escribe o escanea un código.", 422, {"code": "Código obligatorio."})
    scope_store = resolve_store_for_actor(db, actor, store_id)

    device_stmt = select(Device).where(
        or_(
            Device.imei == value,
            Device.barcode == value,
            func.upper(Device.sku) == value.upper(),
            Device.serial_number == value,
        ),
        Device.deleted_at.is_(None),
    )
    if scope_store is not None:
        device_stmt = device_stmt.where(Device.store_id == scope_store)
    device = db.scalars(device_stmt).first()
    if device is not None:
        payload = serialize_device(db, device)
        payload["scan_type"] = "device"
        return _mask_costs(actor, payload)

    product = db.scalars(
        select(CatalogProduct).where(
            CatalogProduct.barcode == value,
            CatalogProduct.deleted_at.is_(None),
        )
    ).first()
    if product is None:
        product = db.scalars(
            select(CatalogProduct).where(
                func.upper(CatalogProduct.sku) == value.upper(),
                CatalogProduct.deleted_at.is_(None),
            )
        ).first()
    if product is not None:
        category = db.get(Category, product.category_id)
        stmt = select(StockLevel).where(StockLevel.catalog_product_id == product.id)
        if scope_store is not None:
            stmt = stmt.where(StockLevel.store_id == scope_store)
        level = db.scalars(stmt).first()
        quantity = int(level.quantity) if level else 0
        payload = serialize_product(
            product,
            category=category,
            stock_total=quantity,
            stock={
                "store_id": level.store_id if level else scope_store,
                "quantity": quantity,
                "min_quantity": int(level.min_quantity) if level else 0,
            },
            low_stock=bool(level and level.min_quantity > 0 and level.quantity <= level.min_quantity),
        )
        payload["scan_type"] = "product"
        return _mask_costs(actor, payload)

    raise ApiError(
        "No se encontró un dispositivo o producto con ese código.",
        404,
    )
