"""Préstamos entre tiendas y a personas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import (
    CashMovement,
    CatalogProduct,
    Category,
    Device,
    DeviceEvent,
    InvoiceSequence,
    Loan,
    LoanItem,
    Person,
    Sale,
    SaleItem,
    StockLevel,
    StockMovement,
    Store,
    User,
)
from services import purchase_service, sales_service
from services.device_identity import serial_label
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import serialize_loan
from utils.validations import (
    PAYMENT_METHODS,
    optional_text,
    require_int,
    require_text,
    to_money,
    validate_choice,
    validate_cedula,
)

LOAN_TYPES = ("entre_tiendas", "persona")
LOAN_STATUSES = (
    "pendiente_recepcion",
    "abierto",
    "pagado",
    "devuelto",
    "vendido",
    "cancelado",
)
ACTIVE_LOAN_STATUSES = ("pendiente_recepcion", "abierto")
MAX_TERM_DAYS = 365


# ---------------------------------------------------------------------------
# Utilidades internas
# ---------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _include_costs(actor: User) -> bool:
    return actor.role in ("superadministrador", "administrador")


def _locked_loan(db: Session, loan_id: int) -> Loan:
    loan = db.scalars(
        select(Loan).where(Loan.id == loan_id).with_for_update()
    ).first()
    if loan is None:
        raise ApiError("El préstamo no existe.", 404)
    return loan


def _assert_loan_access(actor: User, loan: Loan) -> None:
    if actor.role == "superadministrador":
        return
    store_id = int(actor.store_id or 0)
    if store_id not in (int(loan.origin_store_id), int(loan.destination_store_id or 0)):
        raise ApiError("No tienes acceso a este préstamo.", 403)


def _assert_destination_actor(actor: User, loan: Loan) -> None:
    if actor.role == "superadministrador":
        return
    if int(loan.destination_store_id or 0) != int(actor.store_id or 0):
        raise ApiError(
            "Solo la tienda destino puede confirmar la recepción del préstamo.",
            403,
        )


def _get_level(db: Session, *, store_id: int, product_id: int, lock: bool = False) -> Optional[StockLevel]:
    stmt = select(StockLevel).where(
        StockLevel.store_id == store_id,
        StockLevel.catalog_product_id == product_id,
    )
    if lock:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).first()


def _ensure_level(db: Session, *, store_id: int, product_id: int) -> StockLevel:
    level = _get_level(db, store_id=store_id, product_id=product_id, lock=True)
    if level is None:
        level = StockLevel(
            store_id=store_id,
            catalog_product_id=product_id,
            quantity=0,
            min_quantity=0,
        )
        db.add(level)
        db.flush()
    return level


def _resolve_person(db: Session, actor: User, data: dict[str, Any]) -> Person:
    person_id = data.get("person_id")
    if person_id not in (None, ""):
        return purchase_service.get_person(db, require_int(data, "person_id", "La persona"))
    nested = data.get("person")
    person_data = nested if isinstance(nested, dict) else data
    document_number = validate_cedula(str(person_data.get("document_number", "")))
    existing = db.scalars(
        select(Person).where(
            Person.document_number == document_number,
            Person.deleted_at.is_(None),
        )
    ).first()
    if existing is not None:
        return existing
    return purchase_service.create_person(db, actor, person_data)


def _normalize_items(data: dict[str, Any]) -> list[dict]:
    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ApiError(
            "Agrega al menos un equipo o producto al préstamo.",
            422,
            {"items": "El préstamo debe tener al menos un ítem."},
        )
    if len(raw_items) > 50:
        raise ApiError(
            "Un préstamo no puede tener más de 50 ítems.",
            422,
            {"items": "Máximo 50 ítems por préstamo."},
        )
    normalized: list[dict] = []
    seen_devices: set[int] = set()
    seen_products: set[int] = set()
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            raise ApiError(
                f"El ítem #{index} no tiene datos válidos.",
                422,
                {"items": f"Revisa el ítem #{index}."},
            )
        item_type = str(raw.get("type") or "").strip().lower()
        if not item_type:
            item_type = "device" if raw.get("device_id") not in (None, "") else "product"
        if item_type not in ("device", "product"):
            raise ApiError(
                f"El tipo del ítem #{index} no es válido.",
                422,
                {"items": "Usa 'device' o 'product'."},
            )
        if item_type == "device":
            device_id = require_int(raw, "device_id", f"El equipo del ítem #{index}")
            if device_id in seen_devices:
                raise ApiError(
                    "El equipo está repetido en el préstamo.",
                    422,
                    {"items": f"Equipo repetido en el ítem #{index}."},
                )
            seen_devices.add(device_id)
            normalized.append({"type": "device", "device_id": device_id, "quantity": 1, "raw": raw, "index": index})
        else:
            product_id = require_int(
                raw, "catalog_product_id", f"El producto del ítem #{index}"
            )
            if product_id in seen_products:
                raise ApiError(
                    "El producto está repetido en el préstamo; ajusta la cantidad.",
                    422,
                    {"items": f"Producto repetido en el ítem #{index}."},
                )
            seen_products.add(product_id)
            quantity = require_int(
                raw, "quantity", f"La cantidad del ítem #{index}", minimum=1, maximum=999
            )
            normalized.append(
                {"type": "product", "catalog_product_id": product_id, "quantity": quantity, "raw": raw, "index": index}
            )
    return normalized


def _prepare_items(db: Session, *, store_id: int, normalized: list[dict]) -> list[dict]:
    prepared: list[dict] = []
    for entry in normalized:
        index = entry["index"]
        if entry["type"] == "device":
            device = db.scalars(
                select(Device).where(Device.id == entry["device_id"]).with_for_update()
            ).first()
            if device is None or device.deleted_at is not None:
                raise ApiError("El equipo no existe.", 404)
            if int(device.store_id) != int(store_id):
                raise ApiError(
                    "El equipo no pertenece a la tienda de origen.",
                    403,
                    {"items": f"Equipo de otra tienda en el ítem #{index}."},
                )
            if device.status != "en_stock":
                raise ApiError(
                    "El equipo no está disponible para préstamo.",
                    409,
                    {"items": f"Estado de {device.imei}: {device.status}."},
                )
            prepared.append(
                {
                    "type": "device",
                    "device": device,
                    "quantity": 1,
                    "cost": Decimal(str(device.purchase_price or 0)),
                    "suggested_price": Decimal(str(device.sale_price or 0)),
                    "raw": entry["raw"],
                }
            )
        else:
            product = db.get(CatalogProduct, entry["catalog_product_id"])
            if product is None or product.deleted_at is not None:
                raise ApiError("El producto no existe.", 404)
            if not product.is_active:
                raise ApiError(
                    "El producto está inactivo.",
                    422,
                    {"items": f"Producto inactivo en el ítem #{index}."},
                )
            category = db.get(Category, product.category_id)
            if category is None or category.control_type != "por_cantidad":
                raise ApiError(
                    "Los equipos serializados se prestan por IMEI, no por cantidad.",
                    422,
                    {"items": f"Producto no prestable por cantidad en el ítem #{index}."},
                )
            level = _get_level(
                db, store_id=store_id, product_id=product.id, lock=True
            )
            available = int(level.quantity) if level else 0
            quantity = int(entry["quantity"])
            if level is None or available < quantity:
                raise ApiError(
                    "No hay stock suficiente para el préstamo.",
                    409,
                    {"items": f"Disponible de {product.name}: {available}."},
                )
            prepared.append(
                {
                    "type": "product",
                    "product": product,
                    "level": level,
                    "quantity": quantity,
                    "cost": Decimal(str(product.cost or 0)),
                    "suggested_price": Decimal(str(product.suggested_price or 0)),
                    "raw": entry["raw"],
                }
            )
    return prepared


def _person_loan_pricing(
    data: dict[str, Any], prepared: list[dict]
) -> tuple[int, Decimal]:
    """Valida el plazo y los precios de un préstamo a persona (venta a crédito)."""
    days = require_int(
        data,
        "days",
        "El plazo en días",
        minimum=1,
        maximum=MAX_TERM_DAYS,
    )
    total = Decimal("0")
    for item in prepared:
        if item["type"] == "device":
            label = f"{item['device'].brand} {item['device'].model}".strip()
        else:
            label = item["product"].name
        cost = item["cost"]
        raw_price = item["raw"].get("unit_price")
        if raw_price in (None, ""):
            unit_price = item["suggested_price"]
        else:
            unit_price = to_money(raw_price, f"El precio de {label}")
        if unit_price < cost:
            raise ApiError(
                "El precio no puede ser menor al costo de compra.",
                422,
                {
                    "items": (
                        f"{label}: precio mínimo {cost:.2f} "
                        "(costo de compra)."
                    )
                },
            )
        item["unit_price"] = unit_price
        item["unit_cost"] = cost
        total += unit_price * int(item["quantity"])
    if total <= 0:
        raise ApiError(
            "El total del préstamo debe ser mayor que cero.",
            422,
            {"items": "Define un precio de venta para los ítems."},
        )
    return days, total


def _destination_label(loan_type: str, destination: Optional[Store], person: Optional[Person]) -> str:
    if loan_type == "entre_tiendas" and destination is not None:
        return destination.name
    if person is not None:
        return f"{person.first_name} {person.last_name}".strip()
    return "destino externo"


# ---------------------------------------------------------------------------
# Opciones y consulta
# ---------------------------------------------------------------------------
def get_loan_options(db: Session, actor: User, store_id: Optional[int] = None) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id, required=True, active=True)
    store = db.get(Store, scope_store)
    costs_visible = actor.role in ("superadministrador", "administrador")

    devices = db.scalars(
        select(Device)
        .where(
            Device.store_id == scope_store,
            Device.status == "en_stock",
            Device.deleted_at.is_(None),
        )
        .order_by(Device.brand, Device.model, Device.id)
    ).all()
    device_rows = [
        {
            "id": device.id,
            "device_id": device.id,
            "imei": device.imei,
            "brand": device.brand,
            "model": device.model,
            "title": f"{device.brand} {device.model}".strip(),
            "color": device.color,
            "memory_gb": device.memory_gb,
            "battery_percent": device.battery_percent,
            "condition": device.condition,
            "sale_price": float(device.sale_price or 0),
            "cost": float(device.purchase_price or 0) if costs_visible else None,
        }
        for device in devices
    ]

    product_rows = db.execute(
        select(CatalogProduct, Category, StockLevel)
        .join(Category, Category.id == CatalogProduct.category_id)
        .join(
            StockLevel,
            (StockLevel.catalog_product_id == CatalogProduct.id)
            & (StockLevel.store_id == scope_store),
        )
        .where(
            CatalogProduct.deleted_at.is_(None),
            CatalogProduct.is_active.is_(True),
            Category.is_active.is_(True),
            Category.control_type == "por_cantidad",
            StockLevel.quantity > 0,
        )
        .order_by(CatalogProduct.name)
    ).all()
    products = [
        {
            "id": product.id,
            "catalog_product_id": product.id,
            "name": product.name,
            "title": f"{product.brand or ''} {product.name}".strip(),
            "brand": product.brand,
            "sku": product.sku,
            "barcode": product.barcode,
            "category_name": category.name,
            "price": float(product.suggested_price or 0),
            "cost": float(product.cost or 0) if costs_visible else None,
            "stock": int(level.quantity),
        }
        for product, category, level in product_rows
    ]

    destination_stores = db.scalars(
        select(Store)
        .where(
            Store.is_active.is_(True),
            Store.deleted_at.is_(None),
            Store.id != scope_store,
        )
        .order_by(Store.name)
    ).all()

    return {
        "store_id": scope_store,
        "store_name": store.name if store else None,
        "devices": device_rows,
        "products": products,
        "stores": [
            {"id": destination.id, "name": destination.name, "code": destination.code}
            for destination in destination_stores
        ],
        "loan_alert_days": Config.LOAN_ALERT_DAYS,
        "max_term_days": MAX_TERM_DAYS,
        "costs_visible": costs_visible,
        "payment_methods": list(PAYMENT_METHODS),
        "can_cross_store": actor.role in ("superadministrador", "administrador"),
    }


def scan_for_loan(
    db: Session,
    actor: User,
    code: str,
    *,
    store_id: Optional[int] = None,
) -> dict:
    """Busca por IMEI, código de barras o SKU un ítem prestable de la tienda."""
    value = (code or "").strip()
    if not value:
        raise ApiError(
            "Escribe o escanea un código.", 422, {"code": "Código obligatorio."}
        )
    scope_store = resolve_store_for_actor(
        db, actor, store_id, required=True, active=True
    )
    costs_visible = _include_costs(actor)

    device = db.scalars(
        select(Device).where(
            Device.imei == value,
            Device.store_id == scope_store,
            Device.deleted_at.is_(None),
        )
    ).first()
    if device is not None:
        if device.status != "en_stock":
            raise ApiError(
                "El equipo no está disponible para préstamo.",
                409,
                {"code": f"Estado actual: {device.status}."},
            )
        return {
            "type": "device",
            "item": {
                "id": device.id,
                "device_id": device.id,
                "title": f"{device.brand} {device.model}".strip(),
                "brand": device.brand,
                "model": device.model,
                "imei": device.imei,
                "color": device.color,
                "memory_gb": device.memory_gb,
                "battery_percent": device.battery_percent,
                "condition": device.condition,
                "price": float(device.sale_price or 0),
                "sale_price": float(device.sale_price or 0),
                "cost": float(device.purchase_price or 0) if costs_visible else None,
            },
        }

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
    if product is None:
        raise ApiError(
            "No encontramos un equipo o producto con ese código.",
            404,
            {"code": "Código no registrado en esta tienda."},
        )
    if not product.is_active:
        raise ApiError(
            "El producto está inactivo.", 409, {"code": "Producto inactivo."}
        )
    category = db.get(Category, product.category_id)
    if category is None or category.control_type != "por_cantidad":
        raise ApiError(
            "Los equipos serializados se prestan por IMEI.",
            422,
            {"code": "Producto no prestable por cantidad."},
        )
    level = _get_level(db, store_id=scope_store, product_id=product.id)
    quantity = int(level.quantity) if level else 0
    if quantity <= 0:
        raise ApiError(
            "El producto no tiene stock en esta tienda.",
            409,
            {"code": "Sin stock."},
        )
    return {
        "type": "product",
        "item": {
            "id": product.id,
            "catalog_product_id": product.id,
            "name": product.name,
            "title": f"{product.brand or ''} {product.name}".strip(),
            "brand": product.brand,
            "sku": product.sku,
            "barcode": product.barcode,
            "category_name": category.name,
            "price": float(product.suggested_price or 0),
            "sale_price": float(product.suggested_price or 0),
            "cost": float(product.cost or 0) if costs_visible else None,
            "stock": quantity,
        },
    }


def list_loans(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    status: Optional[str] = None,
    loan_type: Optional[str] = None,
    search: Optional[str] = None,
    overdue: bool = False,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Loan)
    if scope_store is not None:
        stmt = stmt.where(
            or_(
                Loan.origin_store_id == scope_store,
                Loan.destination_store_id == scope_store,
            )
        )
    if status:
        stmt = stmt.where(
            Loan.status
            == validate_choice(status, LOAN_STATUSES, "El estado del préstamo", "status")
        )
    if loan_type:
        stmt = stmt.where(
            Loan.loan_type
            == validate_choice(loan_type, LOAN_TYPES, "El tipo de préstamo", "loan_type")
        )
    if overdue:
        now = _now()
        cutoff_dt = now - timedelta(days=Config.LOAN_ALERT_DAYS)
        stmt = stmt.where(
            Loan.status.in_(ACTIVE_LOAN_STATUSES),
            or_(
                (Loan.loan_type == "persona")
                & Loan.due_date.is_not(None)
                & (Loan.due_date <= now),
                (Loan.loan_type != "persona") & (Loan.loan_date <= cutoff_dt),
            ),
        )
    if search:
        value = search.strip()
        like = f"%{value.lower()}%"
        person_match = select(Person.id).where(
            or_(
                func.lower(Person.first_name).like(like),
                func.lower(Person.last_name).like(like),
                Person.document_number.like(f"%{value}%"),
                func.coalesce(Person.phone, "").like(f"%{value}%"),
            )
        )
        store_match = select(Store.id).where(
            or_(
                func.lower(Store.name).like(like),
                func.upper(Store.code).like(f"%{value.upper()}%"),
            )
        )
        device_match = (
            select(LoanItem.loan_id)
            .join(Device, Device.id == LoanItem.device_id)
            .where(
                or_(
                    Device.imei.like(f"%{value}%"),
                    func.lower(Device.brand).like(like),
                    func.lower(Device.model).like(like),
                )
            )
        )
        product_match = (
            select(LoanItem.loan_id)
            .join(CatalogProduct, CatalogProduct.id == LoanItem.catalog_product_id)
            .where(
                or_(
                    func.lower(CatalogProduct.name).like(like),
                    func.upper(CatalogProduct.sku).like(f"%{value.upper()}%"),
                )
            )
        )
        stmt = stmt.where(
            or_(
                Loan.person_id.in_(person_match),
                Loan.origin_store_id.in_(store_match),
                Loan.destination_store_id.in_(store_match),
                Loan.id.in_(device_match),
                Loan.id.in_(product_match),
                func.lower(func.coalesce(Loan.notes, "")).like(like),
            )
        )

    priority = case((Loan.status.in_(ACTIVE_LOAN_STATUSES), 0), else_=1)
    loans = db.scalars(
        stmt.order_by(priority, Loan.loan_date.desc(), Loan.id.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    ids = [loan.id for loan in loans]
    counts: dict[int, tuple[int, int]] = {}
    if ids:
        rows = db.execute(
            select(
                LoanItem.loan_id,
                func.count(LoanItem.id),
                func.count(LoanItem.device_id),
            )
            .where(LoanItem.loan_id.in_(ids))
            .group_by(LoanItem.loan_id)
        ).all()
        counts = {
            int(loan_id): (int(item_count), int(device_count))
            for loan_id, item_count, device_count in rows
        }
    result = []
    for loan in loans:
        item_count, device_count = counts.get(loan.id, (0, 0))
        result.append(
            serialize_loan(
                db,
                loan,
                include_items=False,
                item_count=item_count,
                device_count=device_count,
                include_costs=_include_costs(actor),
            )
        )
    return result


def get_loan(db: Session, actor: User, loan_id: int) -> dict:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise ApiError("El préstamo no existe.", 404)
    _assert_loan_access(actor, loan)
    return serialize_loan(
        db, loan, include_items=True, include_events=True, include_costs=_include_costs(actor)
    )


# ---------------------------------------------------------------------------
# Crear, confirmar, devolver y cancelar
# ---------------------------------------------------------------------------
def create_loan(db: Session, actor: User, data: dict[str, Any]) -> dict:
    origin_store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    loan_type = validate_choice(
        str(data.get("loan_type", "")),
        LOAN_TYPES,
        "El tipo de préstamo",
        "loan_type",
    )
    if actor.role == "vendedor" and loan_type != "persona":
        raise ApiError(
            "Los vendedores solo pueden registrar préstamos a personas. "
            "Un administrador debe autorizar los traslados entre tiendas.",
            403,
        )

    destination: Optional[Store] = None
    person: Optional[Person] = None
    if loan_type == "entre_tiendas":
        destination_id = require_int(data, "destination_store_id", "La tienda destino")
        destination = db.get(Store, destination_id)
        if destination is None or destination.deleted_at is not None:
            raise ApiError("La tienda destino no existe.", 404)
        if not destination.is_active:
            raise ApiError("La tienda destino está inactiva.", 422, {"destination_store_id": "Tienda inactiva."})
        if int(destination.id) == int(origin_store_id):
            raise ApiError(
                "La tienda destino debe ser distinta a la tienda de origen.",
                422,
                {"destination_store_id": "Elige otra tienda."},
            )
    else:
        person = _resolve_person(db, actor, data)

    notes = optional_text(data, "notes", "Las notas", 2000)
    normalized = _normalize_items(data)
    prepared = _prepare_items(db, store_id=origin_store_id, normalized=normalized)

    days: Optional[int] = None
    total = Decimal("0")
    loan_date = _now()
    due_date: Optional[datetime] = None
    if loan_type == "persona":
        days, total = _person_loan_pricing(data, prepared)
        due_date = loan_date + timedelta(days=days)

    status = "pendiente_recepcion" if loan_type == "entre_tiendas" else "abierto"
    loan = Loan(
        loan_type=loan_type,
        origin_store_id=origin_store_id,
        destination_store_id=destination.id if destination else None,
        person_id=person.id if person else None,
        status=status,
        loan_date=loan_date,
        due_date=due_date,
        term_days=days,
        total=total,
        requested_by=actor.id,
        notes=notes,
    )
    db.add(loan)
    db.flush()

    destination_label = _destination_label(loan_type, destination, person)
    for item in prepared:
        if item["type"] == "device":
            device: Device = item["device"]
            db.add(
                LoanItem(
                    loan_id=loan.id,
                    device_id=device.id,
                    quantity=1,
                    unit_price=item.get("unit_price", Decimal("0")),
                    unit_cost=item.get("unit_cost", Decimal("0")),
                    settlement_status="no_aplica",
                    notes=optional_text(item["raw"], "notes", "Las notas del equipo", 500),
                )
            )
            device.status = "prestado"
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=origin_store_id,
                    user_id=actor.id,
                    person_id=person.id if person else None,
                    event_type="prestamo",
                    description=(
                        f"Préstamo a {destination_label}. "
                        f"Equipo {device.brand} {device.model} · "
                        f"{serial_label(device.imei)} {device.imei}."
                    ),
                    loan_id=loan.id,
                    event_metadata={
                        "loan_id": loan.id,
                        "loan_type": loan_type,
                        "destination": destination_label,
                    },
                )
            )
        else:
            product: CatalogProduct = item["product"]
            level: StockLevel = item["level"]
            level.quantity = int(level.quantity) - int(item["quantity"])
            db.add(
                LoanItem(
                    loan_id=loan.id,
                    catalog_product_id=product.id,
                    quantity=item["quantity"],
                    unit_price=item.get("unit_price", Decimal("0")),
                    unit_cost=item.get("unit_cost", Decimal("0")),
                    settlement_status="no_aplica",
                    notes=optional_text(item["raw"], "notes", "Las notas del producto", 500),
                )
            )
            db.add(
                StockMovement(
                    store_id=origin_store_id,
                    catalog_product_id=product.id,
                    movement_type="prestamo",
                    quantity=-int(item["quantity"]),
                    reason=f"Préstamo #{loan.id} a {destination_label}",
                    reference_type="loan",
                    reference_id=loan.id,
                    user_id=actor.id,
                )
            )

    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_loan",
        entity_type="loan",
        entity_id=loan.id,
        store_id=origin_store_id,
        details={
            "loan_type": loan_type,
            "destination_store_id": destination.id if destination else None,
            "person_id": person.id if person else None,
            "items": len(prepared),
        },
    )
    return serialize_loan(db, loan, include_items=True, include_costs=_include_costs(actor))


def confirm_loan(db: Session, actor: User, loan_id: int) -> dict:
    loan = _locked_loan(db, loan_id)
    _assert_destination_actor(actor, loan)
    if loan.loan_type != "entre_tiendas":
        raise ApiError("Solo los préstamos entre tiendas requieren confirmación.", 409)
    if loan.status != "pendiente_recepcion":
        raise ApiError("El préstamo ya fue confirmado o cerrado.", 409, {"status": loan.status})

    confirmed_at = _now()
    loan.status = "abierto"
    loan.confirmed_by = actor.id
    loan.confirmed_at = confirmed_at
    destination_id = int(loan.destination_store_id)

    items = db.scalars(
        select(LoanItem).where(LoanItem.loan_id == loan.id).order_by(LoanItem.id)
    ).all()
    for item in items:
        if item.device_id is not None:
            device = db.scalars(
                select(Device).where(Device.id == item.device_id).with_for_update()
            ).first()
            if device is None or device.deleted_at is not None:
                raise ApiError("El equipo del préstamo ya no existe.", 409)
            if device.status != "prestado":
                raise ApiError(
                    "El equipo ya no está disponible para recepción.",
                    409,
                    {"items": f"Estado actual de {device.imei}: {device.status}."},
                )
            device.store_id = destination_id
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=destination_id,
                    user_id=actor.id,
                    event_type="recepcion",
                    description="Recepción confirmada por la tienda destino.",
                    loan_id=loan.id,
                    event_metadata={"loan_id": loan.id, "confirmed_at": confirmed_at.isoformat()},
                )
            )
        else:
            level = _ensure_level(
                db,
                store_id=destination_id,
                product_id=item.catalog_product_id,
            )
            level.quantity = int(level.quantity) + int(item.quantity)
            db.add(
                StockMovement(
                    store_id=destination_id,
                    catalog_product_id=item.catalog_product_id,
                    movement_type="prestamo",
                    quantity=int(item.quantity),
                    reason=f"Recepción préstamo #{loan.id}",
                    reference_type="loan",
                    reference_id=loan.id,
                    user_id=actor.id,
                )
            )

    db.flush()
    log_audit(
        db,
        user=actor,
        action="confirm_loan",
        entity_type="loan",
        entity_id=loan.id,
        store_id=destination_id,
        details={"confirmed_at": confirmed_at.isoformat()},
    )
    return serialize_loan(db, loan, include_items=True, include_costs=_include_costs(actor))


def return_loan(db: Session, actor: User, loan_id: int) -> dict:
    loan = _locked_loan(db, loan_id)
    _assert_loan_access(actor, loan)
    if loan.status != "abierto":
        raise ApiError("Solo se pueden devolver préstamos abiertos.", 409, {"status": loan.status})

    returned_at = _now()
    loan.status = "devuelto"
    loan.returned_at = returned_at
    origin_id = int(loan.origin_store_id)
    destination_id = int(loan.destination_store_id) if loan.destination_store_id else None

    items = db.scalars(
        select(LoanItem).where(LoanItem.loan_id == loan.id).order_by(LoanItem.id)
    ).all()
    for item in items:
        if item.device_id is not None:
            device = db.scalars(
                select(Device).where(Device.id == item.device_id).with_for_update()
            ).first()
            if device is None or device.deleted_at is not None:
                raise ApiError("El equipo del préstamo ya no existe.", 409)
            if device.status != "prestado":
                raise ApiError(
                    "El equipo ya no está marcado como prestado; revisa el inventario antes de devolver.",
                    409,
                    {"items": f"Estado actual de {device.imei}: {device.status}."},
                )
            device.store_id = origin_id
            device.status = "en_stock"
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=origin_id,
                    user_id=actor.id,
                    event_type="devolucion",
                    description="Préstamo finalizado y equipo devuelto al inventario.",
                    loan_id=loan.id,
                    event_metadata={"loan_id": loan.id, "returned_at": returned_at.isoformat()},
                )
            )
        else:
            if loan.loan_type == "entre_tiendas" and loan.confirmed_at is not None and destination_id:
                destination_level = _get_level(
                    db, store_id=destination_id, product_id=item.catalog_product_id, lock=True
                )
                available = int(destination_level.quantity) if destination_level else 0
                if destination_level is None or available < int(item.quantity):
                    raise ApiError(
                        "La tienda destino ya no tiene el stock del préstamo.",
                        409,
                        {"items": f"Disponible: {available}."},
                    )
                destination_level.quantity = available - int(item.quantity)
                db.add(
                    StockMovement(
                        store_id=destination_id,
                        catalog_product_id=item.catalog_product_id,
                        movement_type="devolucion",
                        quantity=-int(item.quantity),
                        reason=f"Devolución préstamo #{loan.id}",
                        reference_type="loan",
                        reference_id=loan.id,
                        user_id=actor.id,
                    )
                )
            origin_level = _ensure_level(
                db, store_id=origin_id, product_id=item.catalog_product_id
            )
            origin_level.quantity = int(origin_level.quantity) + int(item.quantity)
            db.add(
                StockMovement(
                    store_id=origin_id,
                    catalog_product_id=item.catalog_product_id,
                    movement_type="devolucion",
                    quantity=int(item.quantity),
                    reason=f"Devolución préstamo #{loan.id}",
                    reference_type="loan",
                    reference_id=loan.id,
                    user_id=actor.id,
                )
            )

    db.flush()
    log_audit(
        db,
        user=actor,
        action="return_loan",
        entity_type="loan",
        entity_id=loan.id,
        store_id=origin_id,
        details={"returned_at": returned_at.isoformat()},
    )
    return serialize_loan(db, loan, include_items=True, include_costs=_include_costs(actor))


def pay_loan(db: Session, actor: User, loan_id: int, data: dict[str, Any]) -> dict:
    """Cobra un préstamo a persona: genera la venta real y cierra la deuda."""
    loan = _locked_loan(db, loan_id)
    _assert_loan_access(actor, loan)
    if loan.loan_type != "persona":
        raise ApiError(
            "Solo los préstamos a personas se cobran; los traslados entre tiendas se devuelven.",
            409,
            {"loan_type": loan.loan_type},
        )
    if loan.status != "abierto":
        raise ApiError(
            "Solo se pueden cobrar préstamos abiertos.",
            409,
            {"status": loan.status},
        )

    payment_method = validate_choice(
        str(data.get("payment_method", "")),
        PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )
    items = db.scalars(
        select(LoanItem).where(LoanItem.loan_id == loan.id).order_by(LoanItem.id)
    ).all()
    if not items:
        raise ApiError("El préstamo no tiene ítems para cobrar.", 409)

    total = sum(
        (Decimal(str(item.unit_price or 0)) * int(item.quantity or 0) for item in items),
        Decimal("0"),
    )
    if total <= 0:
        raise ApiError(
            "El préstamo no tiene un total a cobrar.",
            409,
            {"total": "Registra el precio del préstamo antes de cobrar."},
        )
    breakdown = sales_service._payment_breakdown(
        data, method=payment_method, total=total
    )

    store_id = int(loan.origin_store_id)
    store = db.get(Store, store_id)
    if store is None:
        raise ApiError("La tienda del préstamo no existe.", 404)

    sequence_number, receipt_number = sales_service._next_receipt(db, store)
    paid_at = _now()
    sale = Sale(
        store_id=store_id,
        user_id=actor.id,
        person_id=loan.person_id,
        receipt_number=receipt_number,
        sequence_number=sequence_number,
        subtotal=total,
        discount=Decimal("0"),
        total=total,
        payment_method=payment_method,
        payment_breakdown=breakdown,
        status="completada",
        notes=f"Pago del préstamo #{loan.id}",
        created_at=paid_at,
    )
    db.add(sale)
    db.flush()

    for item in items:
        if item.device_id is not None:
            device = db.scalars(
                select(Device).where(Device.id == item.device_id).with_for_update()
            ).first()
            if device is None or device.deleted_at is not None:
                raise ApiError("El equipo del préstamo ya no existe.", 409)
            if device.status != "prestado":
                raise ApiError(
                    "El equipo ya no está marcado como prestado; revisa el inventario antes de cobrar.",
                    409,
                    {"items": f"Estado actual de {device.imei}: {device.status}."},
                )
            description = (
                f"{device.brand} {device.model} · {serial_label(device.imei)} {device.imei}"
            ).strip()
            device.status = "vendido"
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=store_id,
                    user_id=actor.id,
                    person_id=loan.person_id,
                    event_type="venta",
                    description=(
                        f"Venta a crédito cobrada. Comprobante {receipt_number}. "
                        f"Préstamo #{loan.id}."
                    ),
                    sale_id=sale.id,
                    loan_id=loan.id,
                    event_metadata={
                        "sale_id": sale.id,
                        "loan_id": loan.id,
                        "receipt_number": receipt_number,
                        "payment_method": payment_method,
                    },
                )
            )
        else:
            product = db.get(CatalogProduct, item.catalog_product_id)
            description = (
                f"{product.brand or ''} {product.name}".strip()
                if product is not None
                else "Producto eliminado"
            )
            # El stock ya se descontó al crear el préstamo: no se vuelve a mover.

        line_total = Decimal(str(item.unit_price or 0)) * int(item.quantity or 0)
        db.add(
            SaleItem(
                sale_id=sale.id,
                device_id=item.device_id,
                catalog_product_id=item.catalog_product_id,
                description=description[:200],
                quantity=int(item.quantity or 1),
                unit_price=Decimal(str(item.unit_price or 0)),
                discount=Decimal("0"),
                line_total=line_total,
            )
        )
        item.sale_id = sale.id
        item.settlement_status = "liquidado"

    cash_portion = sales_service._cash_portion(payment_method, breakdown, total)
    if cash_portion > 0:
        db.add(
            CashMovement(
                store_id=store_id,
                user_id=actor.id,
                business_date=sales_service._business_date(db, store),
                movement_type="ingreso",
                concept=f"Pago préstamo #{loan.id} · Venta {receipt_number}",
                amount=cash_portion,
                payment_method="efectivo",
                reference_type="sale",
                reference_id=sale.id,
            )
        )

    loan.status = "pagado"
    loan.paid_at = paid_at
    loan.payment_method = payment_method
    loan.payment_breakdown = breakdown
    loan.sale_id = sale.id
    loan.total = total

    db.flush()
    log_audit(
        db,
        user=actor,
        action="pay_loan",
        entity_type="loan",
        entity_id=loan.id,
        store_id=store_id,
        details={
            "sale_id": sale.id,
            "receipt_number": receipt_number,
            "total": str(total),
            "payment_method": payment_method,
        },
    )
    return serialize_loan(
        db, loan, include_items=True, include_events=True, include_costs=_include_costs(actor)
    )


def cancel_loan(db: Session, actor: User, loan_id: int, data: dict[str, Any]) -> dict:
    loan = _locked_loan(db, loan_id)
    _assert_loan_access(actor, loan)
    if loan.status != "pendiente_recepcion":
        raise ApiError(
            "Solo se pueden cancelar préstamos pendientes de recepción.",
            409,
            {"status": loan.status},
        )
    reason = require_text(data, "reason", "El motivo de la cancelación", 5, 500)
    origin_id = int(loan.origin_store_id)

    loan.status = "cancelado"
    loan.notes = (loan.notes + "\n" if loan.notes else "") + f"[Cancelado] {reason}"

    items = db.scalars(
        select(LoanItem).where(LoanItem.loan_id == loan.id).order_by(LoanItem.id)
    ).all()
    for item in items:
        if item.device_id is not None:
            device = db.scalars(
                select(Device).where(Device.id == item.device_id).with_for_update()
            ).first()
            if device is None or device.deleted_at is not None:
                raise ApiError("El equipo del préstamo ya no existe.", 409)
            if device.status != "prestado":
                raise ApiError(
                    "El equipo ya no está marcado como prestado; revisa el inventario antes de cancelar.",
                    409,
                    {"items": f"Estado actual de {device.imei}: {device.status}."},
                )
            device.store_id = origin_id
            device.status = "en_stock"
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=origin_id,
                    user_id=actor.id,
                    event_type="devolucion",
                    description=f"Préstamo cancelado. Motivo: {reason}",
                    loan_id=loan.id,
                    event_metadata={"loan_id": loan.id, "reason": reason},
                )
            )
        else:
            level = _ensure_level(
                db, store_id=origin_id, product_id=item.catalog_product_id
            )
            level.quantity = int(level.quantity) + int(item.quantity)
            db.add(
                StockMovement(
                    store_id=origin_id,
                    catalog_product_id=item.catalog_product_id,
                    movement_type="devolucion",
                    quantity=int(item.quantity),
                    reason=f"Cancelación préstamo #{loan.id}",
                    reference_type="loan",
                    reference_id=loan.id,
                    user_id=actor.id,
                )
            )

    db.flush()
    log_audit(
        db,
        user=actor,
        action="cancel_loan",
        entity_type="loan",
        entity_id=loan.id,
        store_id=origin_id,
        details={"reason": reason},
    )
    return serialize_loan(db, loan, include_items=True, include_costs=_include_costs(actor))
