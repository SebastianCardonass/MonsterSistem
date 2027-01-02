"""Ventas: carrito, comprobante, historial y anulaciones."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import Date, func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import (
    CashClosing,
    CashMovement,
    CashOpening,
    CatalogProduct,
    Category,
    Debt,
    Device,
    DeviceEvent,
    InvoiceSequence,
    Person,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    Setting,
    StockLevel,
    StockMovement,
    Store,
    User,
)
from services import (
    code_service,
    device_photo_service,
    layaway_service,
    purchase_service,
    settings_service,
)
from services.device_identity import (
    assert_reactivable,
    category_kind,
    find_device_by_serial,
    reactivate_device,
    resolve_serial,
    serial_label,
)
from services.purchase_service import _assert_used_category, _parse_screen
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.query import business_date_filters
from utils.serializers import serialize_sale, serialize_store
from utils.validations import (
    DEVICE_CONDITIONS,
    PAYMENT_METHODS,
    SIM_TYPES,
    optional_text,
    parse_bool,
    parse_optional_int,
    require_int,
    require_text,
    to_money,
    validate_choice,
)

SALE_STATUSES = ("completada", "anulada")
BREAKDOWN_METHODS = ("efectivo", "transferencia", "tarjeta")
TRANSFER_KEY_RE = re.compile(r"^transferencia(_\d+)?$")
TALONARIO_RE = re.compile(r"^[A-Z0-9][A-Z0-9/._-]{0,29}$")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _business_date(db: Session, store: Store) -> date:
    return db.execute(
        select(func.timezone(store.timezone or Config.STORE_TIMEZONE, func.now()).cast(Date))
    ).scalar_one()


def _money_text(value: Decimal | float | int) -> str:
    return f"{Decimal(str(value)).quantize(Decimal('0.01'))}"


def _payable_total(sale: Sale) -> Decimal:
    """Total que realmente entra a caja: excluye equipos con deuda pendiente."""
    return _money(Decimal(str(sale.total or 0)) - Decimal(str(sale.debt_pending_total or 0)))


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _transfer_keys(breakdown: dict) -> list[str]:
    return [key for key in breakdown if str(key).startswith("transferencia")]


def _assert_cash_open(db: Session, store: Store) -> None:
    business_date = _business_date(db, store)
    opening = db.scalars(
        select(CashOpening).where(
            CashOpening.store_id == store.id,
            CashOpening.business_date == business_date,
        )
    ).first()
    if opening is None:
        raise ApiError(
            "La caja está cerrada. Abre la caja del día antes de vender.",
            409,
            {"cash": "Registra la apertura de caja para poder vender."},
        )
    closing = db.scalars(
        select(CashClosing).where(
            CashClosing.store_id == store.id,
            CashClosing.business_date == business_date,
        )
    ).first()
    if closing is not None and closing.status == "cerrada":
        raise ApiError(
            "La caja del día está cerrada. Reábrela antes de registrar ventas.",
            409,
            {"cash": "La caja está cerrada."},
        )


def _parse_date(value: Optional[str], field: str) -> Optional[date]:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ApiError(
            f"La fecha {field} no es válida.",
            400,
            {field: "Usa el formato AAAA-MM-DD."},
        ) from exc


def _assert_store_sale(db: Session, actor: User, sale: Sale) -> None:
    if actor.role != "superadministrador" and int(sale.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a esta venta.", 403)


def _get_sale_row(db: Session, sale_id: int) -> Sale:
    sale = db.get(Sale, sale_id)
    if sale is None or sale.deleted_at is not None:
        raise ApiError("La venta no existe.", 404)
    return sale


def _locked_level(db: Session, *, store_id: int, product_id: int) -> Optional[StockLevel]:
    return db.scalars(
        select(StockLevel)
        .where(
            StockLevel.store_id == store_id,
            StockLevel.catalog_product_id == product_id,
        )
        .with_for_update()
    ).first()


def _locked_device(db: Session, device_id: int) -> Device:
    device = db.scalars(
        select(Device).where(Device.id == device_id).with_for_update()
    ).first()
    if device is None or device.deleted_at is not None:
        raise ApiError("El equipo no existe.", 404)
    return device


def _product_payload(product: CatalogProduct, category: Category, stock: int) -> dict:
    return {
        "type": "product",
        "id": product.id,
        "catalog_product_id": product.id,
        "name": product.name,
        "title": f"{product.brand or ''} {product.name}".strip(),
        "brand": product.brand,
        "sku": product.sku,
        "barcode": product.barcode,
        "category_id": product.category_id,
        "category_name": category.name if category else None,
        "price": float(product.suggested_price or 0),
        "stock": int(stock),
    }


def _device_payload(device: Device) -> dict:
    return {
        "type": "device",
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
    }


# ---------------------------------------------------------------------------
# Catálogo para el punto de venta
# ---------------------------------------------------------------------------
def get_sale_options(
    db: Session, actor: User, store_id: Optional[int] = None, *,
    kind: str = "all", search: Optional[str] = None, page: int = 1,
    page_size: Optional[int] = None,
) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id, required=True, active=True)
    store = db.get(Store, scope_store)

    product_stmt = (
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
    )

    device_stmt = (
        select(Device)
        .where(
            Device.store_id == scope_store,
            Device.status == "en_stock",
            Device.deleted_at.is_(None),
        )
    )
    pagination = {}
    if page_size is None:
        kind = "all"
    else:
        kind = validate_choice(kind, ("all", "product", "device"), "El tipo de ítem", "kind")
        page_size = max(1, min(page_size, 100))
        page = max(1, min(page, 2_147_483_647))
        pagination = {
            "page": page,
            "product_count": db.scalar(select(func.count()).select_from(product_stmt.subquery())),
            "device_count": db.scalar(select(func.count()).select_from(device_stmt.subquery())),
        }
        if search:
            term = search.lower()
            product_text = func.lower(func.concat_ws(
                " ", CatalogProduct.name, CatalogProduct.brand, CatalogProduct.name,
                CatalogProduct.brand, CatalogProduct.sku, CatalogProduct.barcode, Category.name,
            ))
            device_text = func.lower(func.concat_ws(
                " ", Device.brand, Device.model, Device.imei, Device.color,
                Device.brand, Device.model, Device.sku, Device.barcode, Device.serial_number,
            ))
            product_stmt = product_stmt.where(product_text.contains(term, autoescape=True))
            device_stmt = device_stmt.where(device_text.contains(term, autoescape=True))
        offset = (page - 1) * page_size
        product_stmt = product_stmt.offset(offset).limit(page_size + 1)
        device_stmt = device_stmt.offset(offset).limit(page_size + 1)

    product_rows = db.execute(
        product_stmt.order_by(CatalogProduct.name, CatalogProduct.id)
    ).all() if kind != "device" else []
    devices = db.scalars(
        device_stmt.order_by(Device.brand, Device.model, Device.id)
    ).all() if kind != "product" else []
    if page_size is not None:
        pagination["has_more"] = len(devices) > page_size or len(product_rows) > page_size
        product_rows = product_rows[:page_size]
        devices = devices[:page_size]
    return {
        "store_id": scope_store,
        "store_name": store.name if store else None,
        "products": [_product_payload(product, category, level.quantity) for product, category, level in product_rows],
        "devices": [_device_payload(device) for device in devices],
        **pagination,
    }


def scan_for_sale(
    db: Session,
    actor: User,
    code: str,
    *,
    store_id: Optional[int] = None,
) -> dict:
    value = (code or "").strip()
    if not value:
        raise ApiError("Escribe o escanea un código.", 422, {"code": "Código obligatorio."})
    scope_store = resolve_store_for_actor(db, actor, store_id, required=True, active=True)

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
                "El equipo no está disponible para la venta.",
                409,
                {"code": f"Estado actual: {device.status}."},
            )
        return {"type": "device", "item": _device_payload(device)}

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
        if not product.is_active:
            raise ApiError("El producto está inactivo.", 409, {"code": "Producto inactivo."})
        category = db.get(Category, product.category_id)
        if category is None or category.control_type != "por_cantidad":
            raise ApiError(
                "Los productos serializados se venden como equipos por IMEI.",
                422,
                {"code": "Producto no vendible por cantidad."},
            )
        level = db.scalars(
            select(StockLevel).where(
                StockLevel.store_id == scope_store,
                StockLevel.catalog_product_id == product.id,
            )
        ).first()
        quantity = int(level.quantity) if level else 0
        if quantity <= 0:
            raise ApiError("El producto no tiene stock en esta tienda.", 409, {"code": "Sin stock."})
        return {"type": "product", "item": _product_payload(product, category, quantity)}

    raise ApiError("No se encontró un producto o equipo con ese código.", 404)


# ---------------------------------------------------------------------------
# Creación de ventas
# ---------------------------------------------------------------------------
def _normalize_items(data: dict[str, Any]) -> list[dict]:
    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ApiError(
            "Agrega al menos un producto o equipo a la venta.",
            422,
            {"items": "La venta debe tener al menos un ítem."},
        )
    if len(raw_items) > 100:
        raise ApiError(
            "Una venta no puede tener más de 100 ítems.",
            422,
            {"items": "Máximo 100 ítems por venta."},
        )
    items = []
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
        items.append({"type": item_type, "raw": raw, "index": index})
    return items


def _prepare_items(
    db: Session,
    *,
    store_id: int,
    normalized: list[dict],
) -> tuple[list[dict], Decimal, Decimal, Decimal, Decimal]:
    prepared: list[dict] = []
    subtotal = Decimal("0")
    line_discounts = Decimal("0")
    gift_total = Decimal("0")
    seen_devices: set[int] = set()
    seen_products: set[int] = set()

    for entry in normalized:
        raw = entry["raw"]
        index = entry["index"]
        item_type = entry["type"]
        line_discount = to_money(raw.get("discount", 0), f"El descuento del ítem #{index}")
        is_gift = False
        debt_pending = False

        if item_type == "device":
            device_id = require_int(raw, "device_id", f"El equipo del ítem #{index}")
            if device_id in seen_devices:
                raise ApiError(
                    "El equipo está repetido en la venta.",
                    422,
                    {"items": f"Equipo repetido en el ítem #{index}."},
                )
            seen_devices.add(device_id)
            device = _locked_device(db, device_id)
            if int(device.store_id) != int(store_id):
                raise ApiError(
                    "El equipo no pertenece a la tienda de la venta.",
                    403,
                    {"items": f"Equipo de otra tienda en el ítem #{index}."},
                )
            if device.status != "en_stock":
                raise ApiError(
                    "El equipo ya no está disponible para la venta.",
                    409,
                    {"items": f"Estado de {device.imei}: {device.status}."},
                )
            if parse_bool(raw.get("is_gift"), False):
                raise ApiError(
                    "Solo los accesorios pueden marcarse como obsequio.",
                    422,
                    {"items": f"El equipo #{index} no puede ser obsequio."},
                )
            balance = _money(
                db.execute(
                    select(func.coalesce(func.sum(Debt.balance), 0)).where(
                        Debt.device_id == device.id,
                        Debt.deleted_at.is_(None),
                        Debt.balance > 0,
                    )
                ).scalar_one()
            )
            debt_pending = bool(device.debt_pending or balance > 0)
            unit_price = Decimal(device.sale_price or 0)
            # El vendedor puede ajustar el precio del equipo en el momento de
            # la venta (por ejemplo, si se negocia por encima del publicado).
            if raw.get("unit_price") not in (None, ""):
                unit_price = to_money(
                    raw.get("unit_price"),
                    f"El precio del equipo #{index}",
                )
            quantity = 1
            description = (
                f"{device.brand} {device.model} · {serial_label(device.imei)} {device.imei}"
            )
            target = {
                "device": device,
                "catalog_product_id": None,
                "device_id": device.id,
            }
        else:
            product_id = require_int(
                raw, "catalog_product_id", f"El producto del ítem #{index}"
            )
            if product_id in seen_products:
                raise ApiError(
                    "El producto está repetido en la venta; ajusta la cantidad.",
                    422,
                    {"items": f"Producto repetido en el ítem #{index}."},
                )
            seen_products.add(product_id)
            product = db.get(CatalogProduct, product_id)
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
                    "Los productos serializados se venden como equipos por IMEI.",
                    422,
                    {"items": f"Producto no vendible por cantidad en el ítem #{index}."},
                )
            quantity = require_int(
                raw, "quantity", f"La cantidad del ítem #{index}", minimum=1, maximum=999
            )
            level = _locked_level(db, store_id=store_id, product_id=product.id)
            available = int(level.quantity) if level else 0
            if level is None or available < quantity:
                raise ApiError(
                    "No hay stock suficiente para completar la venta.",
                    409,
                    {"items": f"Disponible de {product.name}: {available}."},
                )
            unit_price = Decimal(product.suggested_price or 0)
            description = f"{product.brand or ''} {product.name}".strip()
            is_gift = parse_bool(raw.get("is_gift"), False)
            target = {
                "product": product,
                "level": level,
                "catalog_product_id": product.id,
                "device_id": None,
            }

        line_gross = unit_price * quantity
        if line_discount > line_gross:
            raise ApiError(
                "El descuento del ítem supera su valor.",
                422,
                {"items": f"Descuento inválido en el ítem #{index}."},
            )
        line_total = line_gross - line_discount
        gift_value = Decimal("0")
        if is_gift:
            # El obsequio no se cobra al cliente: su valor tasado (gift_value)
            # se descuenta internamente del teléfono y entra como venta del accesorio.
            # A la persona se le sigue cobrando el valor acordado del teléfono.
            raw_val = raw.get("gift_value") or raw.get("discount")
            if raw_val not in (None, ""):
                parsed_val = to_money(raw_val, "El valor del obsequio")
                gift_value = parsed_val if parsed_val > 0 else line_gross
            else:
                gift_value = line_gross
            gift_total += gift_value
            line_discount = Decimal("0")
            line_total = gift_value
            # No se suma al subtotal cobrado al cliente porque el cliente no paga el accesorio
        else:
            subtotal += line_gross
            line_discounts += line_discount
        prepared.append(
            {
                **target,
                "type": item_type,
                "description": description[:200],
                "quantity": quantity,
                "unit_price": unit_price,
                "discount": line_discount,
                "line_total": line_total,
                "is_gift": is_gift,
                "gift_value": gift_value,
                "gift_deduction": Decimal("0"),
                "debt_pending": debt_pending,
            }
        )

    if gift_total > 0:
        device_lines = [item for item in prepared if item["type"] == "device"]
        if not device_lines:
            raise ApiError(
                "Los obsequios requieren al menos un equipo en la venta.",
                422,
                {"items": "Agrega el equipo que absorbe el valor del obsequio."},
            )
        device_total = sum(
            (item["line_total"] for item in device_lines), Decimal("0")
        )
        if device_total <= 0 or gift_total > device_total:
            raise ApiError(
                "El valor del obsequio supera el valor de los equipos.",
                422,
                {"items": "Ajusta el obsequio o el precio de los equipos."},
            )

        # Restar el valor del obsequio al valor que se guarda en la venta del teléfono
        remaining_gift = gift_total
        for dev in device_lines:
            if remaining_gift <= 0:
                break
            deduction = min(dev["line_total"], remaining_gift)
            dev["line_total"] -= deduction
            dev["discount"] += deduction
            dev["gift_deduction"] = deduction
            # NOTA: NO sumar deduction a line_discounts porque a la persona se le cobra
            # el valor total del teléfono (ej. 550.000). El traspaso es interno entre líneas.
            remaining_gift -= deduction

    debt_pending_total = sum(
        (item["line_total"] for item in prepared if item.get("debt_pending")),
        Decimal("0"),
    )
    return prepared, subtotal, line_discounts, gift_total, debt_pending_total


def _normalize_talonario(data: dict[str, Any]) -> Optional[str]:
    """Número de la libreta física de comprobantes usada en la venta."""
    value = re.sub(r"\s+", "", str(data.get("talonario_number") or "")).upper()
    if not value:
        return None
    if not TALONARIO_RE.match(value):
        raise ApiError(
            "El número de talonario no es válido.",
            422,
            {
                "talonario_number": (
                    "Hasta 30 caracteres de letras, números, / . _ - (sin espacios)."
                )
            },
        )
    return value


def _payment_breakdown(data: dict[str, Any], *, method: str, total: Decimal) -> dict:
    if method not in ("mixto", "transferencia"):
        return {}
    raw = data.get("payment_breakdown")
    if raw in (None, ""):
        if method == "transferencia":
            return {}
        raise ApiError(
            "El pago mixto necesita el desglose por método.",
            422,
            {"payment_breakdown": "Indica cuánto va en efectivo, transferencia o tarjeta."},
        )
    if not isinstance(raw, dict):
        raise ApiError(
            "El desglose del pago no es válido.",
            422,
            {"payment_breakdown": "Envía un objeto con los montos por método."},
        )
    parts: dict[str, Decimal] = {}
    for key, value in raw.items():
        normalized_key = str(key).strip().lower()
        if normalized_key not in BREAKDOWN_METHODS and not TRANSFER_KEY_RE.match(
            normalized_key
        ):
            continue
        if value in (None, ""):
            continue
        amount = to_money(value, f"El monto en {normalized_key}")
        if amount > 0:
            parts[normalized_key] = amount
    if method == "mixto" and len(parts) < 2:
        raise ApiError(
            "El pago mixto debe combinar al menos dos métodos.",
            422,
            {"payment_breakdown": "Usa dos o más métodos con valor mayor que cero."},
        )
    if not parts:
        raise ApiError(
            "El desglose del pago no tiene montos.",
            422,
            {"payment_breakdown": "Indica al menos un método con valor."},
        )
    difference = sum(parts.values(), Decimal("0")) - total
    if difference != Decimal("0.00"):
        raise ApiError(
            "El desglose del pago no coincide con el total.",
            422,
            {"payment_breakdown": f"Total: {_money_text(total)}."},
        )
    return {key: float(value) for key, value in parts.items()}


def _resolve_buyer(
    db: Session, actor: User, store_id: int, data: dict[str, Any]
) -> Optional[Person]:
    if (
        data.get("person_id") in (None, "")
        and not isinstance(data.get("person"), dict)
        and data.get("document_number") in (None, "")
    ):
        return None
    return purchase_service.resolve_customer(db, actor, store_id, data)


def _next_receipt(db: Session, store: Store) -> tuple[int, str]:
    sequence = db.scalars(
        select(InvoiceSequence)
        .where(InvoiceSequence.store_id == store.id)
        .with_for_update()
    ).first()
    if sequence is None:
        sequence = InvoiceSequence(store_id=store.id, prefix=store.code, next_number=1)
        db.add(sequence)
        db.flush()
    number = int(sequence.next_number)
    prefix = sequence.prefix or store.code
    sequence.next_number = number + 1
    return number, f"{prefix}-{number:06d}"


def _prepare_trade_in(
    db: Session,
    actor: User,
    store_id: int,
    buyer: Optional[Person],
    raw: Optional[dict[str, Any]],
) -> Optional[dict[str, Any]]:
    if not raw or not isinstance(raw, dict):
        return None

    # Si viene un objeto vacío o sin datos mínimos, no hay retoma
    if not raw.get("category_id") and not raw.get("imei") and not raw.get("brand"):
        return None

    if buyer is None:
        raise ApiError(
            "Para recibir un equipo en parte de pago (retoma) debes registrar al cliente / comprador.",
            422,
            {"person_id": "El comprador es obligatorio para recibir una retoma."},
        )

    category = _assert_used_category(
        db,
        require_int(raw, "category_id", "La categoría del equipo en retoma"),
    )
    imei = resolve_serial(db, category, raw.get("imei"))
    existing = find_device_by_serial(db, imei)
    if existing is not None:
        assert_reactivable(actor, existing, store_id)

    brand = require_text(raw, "brand", "La marca del equipo en retoma", 2, 80)
    model = require_text(raw, "model", "El modelo del equipo en retoma", 2, 120)
    color = optional_text(raw, "color", "El color del equipo en retoma", 60)
    observations = optional_text(
        raw, "observations", "Las observaciones del equipo en retoma", 2000
    )
    memory_gb = parse_optional_int(raw.get("memory_gb"), "memory_gb", 1, 4096)
    battery_percent = parse_optional_int(
        raw.get("battery_percent"), "battery_percent", 0, 100
    )
    condition = validate_choice(
        str(raw.get("condition", "recibido")),
        DEVICE_CONDITIONS,
        "La condición del equipo en retoma",
        "condition",
    )
    repair_pending = parse_bool(raw.get("repair_pending"), False)
    raw_serial = re.sub(r"\s+", "", str(raw.get("imei") or ""))
    serial_number = optional_text(raw, "serial_number", "El serial", 120)
    if not serial_number and category_kind(category) == "laptop" and raw_serial:
        serial_number = raw_serial[:120]
    processor = optional_text(raw, "processor", "El procesador", 120)
    ram_gb = parse_optional_int(raw.get("ram_gb"), "ram_gb", 1, 4096)
    storage_gb = parse_optional_int(raw.get("storage_gb"), "storage_gb", 1, 100000)
    screen_inches = _parse_screen(raw.get("screen_inches"))
    sim_type = None
    if raw.get("sim_type") not in (None, "") and category_kind(category) == "phone":
        sim_type = validate_choice(
            str(raw.get("sim_type")),
            SIM_TYPES,
            "El tipo de SIM del equipo en retoma",
            "sim_type",
        )

    purchase_price = to_money(
        raw.get("purchase_price"), "El valor de retoma del equipo"
    )
    if purchase_price <= 0:
        raise ApiError(
            "El valor de retoma del equipo debe ser mayor que cero.",
            422,
            {"trade_in": "Valor de retoma inválido."},
        )
    sale_price = to_money(
        raw.get("sale_price", 0), "El precio estimado de venta de la retoma"
    )

    return {
        "category": category,
        "imei": imei,
        "existing": existing,
        "brand": brand,
        "model": model,
        "color": color,
        "observations": observations,
        "memory_gb": memory_gb,
        "battery_percent": battery_percent,
        "condition": condition,
        "repair_pending": repair_pending,
        "sim_type": sim_type,
        "serial_number": serial_number,
        "processor": processor,
        "ram_gb": ram_gb,
        "storage_gb": storage_gb,
        "screen_inches": screen_inches,
        "purchase_price": purchase_price,
        "sale_price": sale_price,
    }


def create_sale(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db,
        actor,
        data.get("store_id"),
        required=True,
        active=True,
    )
    store = db.get(Store, store_id)
    _assert_cash_open(db, store)
    buyer = _resolve_buyer(db, actor, store_id, data)
    payment_method = validate_choice(
        str(data.get("payment_method", "")),
        PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )
    notes = optional_text(data, "notes", "Las notas", 2000)
    normalized = _normalize_items(data)
    layaway = layaway_service.prepare_for_sale(
        db, actor, store_id, data.get("layaway_id"), buyer
    )
    (
        prepared,
        subtotal,
        line_discounts,
        gift_total,
        debt_pending_total,
    ) = _prepare_items(db, store_id=store_id, normalized=normalized)

    has_serialized = any(item["type"] == "device" for item in prepared)
    if has_serialized and buyer is None:
        raise ApiError(
            "Para vender un equipo serializado registra al comprador.",
            422,
            {"person_id": "El comprador es obligatorio para equipos con IMEI."},
        )

    talonario_number = _normalize_talonario(data)
    if has_serialized and not talonario_number:
        raise ApiError(
            "Indica el número de talonario de la venta.",
            422,
            {
                "talonario_number": (
                    "Obligatorio cuando la venta incluye teléfonos, tablets, "
                    "relojes o portátiles."
                )
            },
        )

    trade_in_item = _prepare_trade_in(
        db,
        actor=actor,
        store_id=store_id,
        buyer=buyer,
        raw=data.get("trade_in"),
    )
    trade_in_total = trade_in_item["purchase_price"] if trade_in_item else Decimal("0")

    global_discount = to_money(data.get("discount", 0), "El descuento")
    max_discount = subtotal - line_discounts
    if global_discount > max_discount:
        raise ApiError(
            "El descuento supera el valor de la venta.",
            422,
            {"discount": f"Máximo permitido: {_money_text(max_discount)}."},
        )
    discount = line_discounts + global_discount
    total = subtotal - discount
    if trade_in_total > total:
        raise ApiError(
            f"El valor de retoma ({_money_text(trade_in_total)}) no puede superar el total de la venta ({_money_text(total)}).",
            422,
            {"trade_in": "La retoma supera el total de la venta."},
        )
    payable_total = total - debt_pending_total - trade_in_total
    deposit_total = Decimal("0")
    if layaway is not None:
        deposit_total = layaway_service.deposit_for_sale(
            db,
            layaway,
            prepared,
            available=payable_total,
            global_discount=global_discount,
            has_debt=debt_pending_total > 0,
        )
        payable_total -= deposit_total
    breakdown = _payment_breakdown(data, method=payment_method, total=payable_total)

    sequence_number, receipt_number = _next_receipt(db, store)
    sale = Sale(
        store_id=store_id,
        user_id=actor.id,
        person_id=buyer.id if buyer else None,
        receipt_number=receipt_number,
        sequence_number=sequence_number,
        subtotal=subtotal,
        discount=discount,
        total=total,
        payment_method=payment_method,
        payment_breakdown=breakdown,
        talonario_number=talonario_number,
        gift_total=gift_total,
        debt_pending_total=debt_pending_total,
        trade_in_total=trade_in_total,
        layaway_id=layaway.id if layaway is not None else None,
        deposit_total=deposit_total,
        status="completada",
        notes=notes,
    )
    db.add(sale)
    db.flush()

    if trade_in_item is not None:
        buyer_name = f"{buyer.first_name} {buyer.last_name}".strip()
        purchase = Purchase(
            store_id=store_id,
            purchase_type="usado",
            person_id=buyer.id,
            user_id=actor.id,
            total=trade_in_total,
            payment_method="retoma",
            notes=(
                f"Retoma recibida en venta {receipt_number} a {buyer_name}"
                + (f" · {trade_in_item['observations']}" if trade_in_item.get("observations") else "")
            ),
        )
        db.add(purchase)
        db.flush()
        sale.trade_in_purchase_id = purchase.id

        category = trade_in_item["category"]
        fields = {
            "category_id": category.id,
            "brand": trade_in_item["brand"],
            "model": trade_in_item["model"],
            "color": trade_in_item["color"],
            "memory_gb": trade_in_item["memory_gb"],
            "battery_percent": trade_in_item["battery_percent"],
            "condition": trade_in_item["condition"],
            "observations": trade_in_item["observations"],
            "purchase_price": trade_in_item["purchase_price"],
            "sale_price": trade_in_item["sale_price"],
            "repair_pending": trade_in_item["repair_pending"],
            "sim_type": trade_in_item["sim_type"],
            "serial_number": trade_in_item["serial_number"],
            "processor": trade_in_item["processor"],
            "ram_gb": trade_in_item["ram_gb"],
            "storage_gb": trade_in_item["storage_gb"],
            "screen_inches": trade_in_item["screen_inches"],
        }
        existing = trade_in_item["existing"]
        if existing is not None:
            device = existing
            reactivate_device(
                db,
                actor,
                device,
                store_id=store_id,
                fields=fields,
                source="used_purchase",
                person_id=buyer.id,
                purchase_id=purchase.id,
                description=f"Retoma recibida en venta {receipt_number} a {buyer_name}: {device.brand} {device.model}",
            )
            code_service.assign_device_codes(db, device)
            db.flush()
        else:
            device = Device(
                imei=trade_in_item["imei"],
                store_id=store_id,
                status="en_stock",
                created_by=actor.id,
                **fields,
            )
            device_photo_service.request_photos(device)
            db.add(device)
            db.flush()
            code_service.assign_device_codes(db, device)
            db.flush()

        serial = f"{serial_label(device.imei)} {device.imei}"
        db.add(
            PurchaseItem(
                purchase_id=purchase.id,
                device_id=device.id,
                description=f"{device.brand} {device.model} · {serial} (Retoma en venta {receipt_number})",
                quantity=1,
                unit_cost=trade_in_item["purchase_price"],
                subtotal=trade_in_item["purchase_price"],
            )
        )
        db.add(
            DeviceEvent(
                device_id=device.id,
                store_id=store_id,
                user_id=actor.id,
                person_id=buyer.id,
                event_type="compra",
                description=f"Retoma recibida en venta {receipt_number} a {buyer_name}"
                + (" · reingreso de equipo vendido" if existing is not None else ""),
                purchase_id=purchase.id,
                sale_id=sale.id,
                event_metadata={
                    "purchase_id": purchase.id,
                    "sale_id": sale.id,
                    "receipt_number": receipt_number,
                    "unit_cost": str(trade_in_item["purchase_price"]),
                    "payment_method": "retoma",
                    "repair_pending": trade_in_item["repair_pending"],
                    "reentry": existing is not None,
                },
            )
        )

    for item in prepared:
        db.add(
            SaleItem(
                sale_id=sale.id,
                device_id=item["device_id"],
                catalog_product_id=item["catalog_product_id"],
                description=item["description"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                discount=item["discount"],
                line_total=item["line_total"],
                is_gift=item["is_gift"],
                gift_value=item["gift_value"],
                gift_deduction=item.get("gift_deduction", Decimal("0")),
                debt_pending=item["debt_pending"],
            )
        )

        if item["type"] == "device":
            device: Device = item["device"]
            device.status = "vendido"
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=store_id,
                    user_id=actor.id,
                    person_id=buyer.id if buyer else None,
                    event_type="venta",
                    description=(
                        f"Venta del equipo. Comprobante {receipt_number}. "
                        f"Total: {_money_text(item['line_total'])}."
                    ),
                    sale_id=sale.id,
                    event_metadata={
                        "sale_id": sale.id,
                        "receipt_number": receipt_number,
                        "payment_method": payment_method,
                        "unit_price": str(item["unit_price"]),
                    },
                )
            )
        else:
            level: StockLevel = item["level"]
            level.quantity = int(level.quantity) - int(item["quantity"])
            db.add(
                StockMovement(
                    store_id=store_id,
                    catalog_product_id=item["catalog_product_id"],
                    movement_type="salida",
                    quantity=-int(item["quantity"]),
                    reason=f"Venta {receipt_number}",
                    reference_type="sale",
                    reference_id=sale.id,
                    user_id=actor.id,
                )
            )

    if layaway is not None:
        layaway_service.complete_with_sale(db, actor, layaway, sale)

    cash_portion = _cash_portion(payment_method, breakdown, payable_total)
    if cash_portion > 0:
        db.add(
            CashMovement(
                store_id=store_id,
                user_id=actor.id,
                business_date=_business_date(db, store),
                movement_type="ingreso",
                concept=f"Venta {receipt_number}",
                amount=cash_portion,
                payment_method="efectivo",
                reference_type="sale",
                reference_id=sale.id,
            )
        )

    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_sale",
        entity_type="sale",
        entity_id=sale.id,
        store_id=store_id,
        details={
            "receipt_number": receipt_number,
            "items": len(prepared),
            "total": str(total),
            "payable_total": str(payable_total),
            "gift_total": str(gift_total),
            "debt_pending_total": str(debt_pending_total),
            "trade_in_total": str(trade_in_total),
            "layaway_id": sale.layaway_id,
            "deposit_total": str(deposit_total),
            "trade_in_purchase_id": sale.trade_in_purchase_id,
            "payment_method": payment_method,
            "talonario_number": talonario_number,
            "person_id": buyer.id if buyer else None,
        },
    )
    return serialize_sale(db, sale, include_items=True)


def _cash_portion(method: str, breakdown: dict, total: Decimal) -> Decimal:
    if method == "efectivo":
        return total
    if method == "mixto":
        return Decimal(str(breakdown.get("efectivo", 0) or 0))
    return Decimal("0")


# ---------------------------------------------------------------------------
# Consulta, historial y anulación
# ---------------------------------------------------------------------------
def list_sales(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    payment_method: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Sale).where(Sale.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(Sale.store_id == scope_store)

    if status:
        stmt = stmt.where(
            Sale.status
            == validate_choice(status, SALE_STATUSES, "El estado de la venta", "status")
        )
    if payment_method:
        stmt = stmt.where(
            Sale.payment_method
            == validate_choice(
                payment_method, PAYMENT_METHODS, "El método de pago", "payment_method"
            )
        )

    timezone_name = Config.STORE_TIMEZONE
    if scope_store is not None:
        store = db.get(Store, scope_store)
        if store is not None and store.timezone:
            timezone_name = store.timezone

    if actor.role == "vendedor":
        today = db.execute(
            select(func.timezone(timezone_name, func.now()).cast(Date))
        ).scalar_one()
        stmt = stmt.where(*business_date_filters(Sale.created_at, timezone_name, today, today))
    else:
        start = _parse_date(date_from, "date_from")
        end = _parse_date(date_to, "date_to")
        if start is not None and end is not None and start > end:
            raise ApiError("La fecha inicial no puede ser mayor que la final.", 422)
        stmt = stmt.where(*business_date_filters(Sale.created_at, timezone_name, start, end))

    if search:
        value = search.strip()
        like = f"%{value.lower()}%"
        person_match = select(Person.id).where(
            or_(
                func.lower(Person.first_name).like(like),
                func.lower(Person.last_name).like(like),
                Person.document_number.like(f"%{value}%"),
            )
        )
        item_match = select(SaleItem.sale_id).where(
            func.lower(SaleItem.description).like(like)
        )
        device_match = (
            select(SaleItem.sale_id)
            .join(Device, Device.id == SaleItem.device_id)
            .where(Device.imei.like(f"%{value}%"))
        )
        stmt = stmt.where(
            or_(
                func.lower(Sale.receipt_number).like(like),
                func.lower(Sale.talonario_number).like(like),
                Sale.person_id.in_(person_match),
                Sale.id.in_(item_match),
                Sale.id.in_(device_match),
            )
        )

    sales = db.scalars(
        stmt.order_by(Sale.created_at.desc(), Sale.id.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    ids = [sale.id for sale in sales]
    counts: dict[int, tuple[int, int]] = {}
    if ids:
        rows = db.execute(
            select(
                SaleItem.sale_id,
                func.count(SaleItem.id),
                func.count(SaleItem.device_id),
            )
            .where(SaleItem.sale_id.in_(ids))
            .group_by(SaleItem.sale_id)
        ).all()
        counts = {
            sale_id_: (int(item_count), int(device_count))
            for sale_id_, item_count, device_count in rows
        }
    result = []
    for sale in sales:
        item_count, device_count = counts.get(sale.id, (0, 0))
        result.append(
            serialize_sale(
                db,
                sale,
                include_items=False,
                item_count=item_count,
                device_count=device_count,
            )
        )
    return result


def get_sale(db: Session, actor: User, sale_id: int) -> dict:
    sale = _get_sale_row(db, sale_id)
    _assert_store_sale(db, actor, sale)
    return serialize_sale(db, sale, include_items=True)


def cancel_sale(db: Session, actor: User, sale_id: int, data: dict[str, Any]) -> dict:
    sale = db.scalars(
        select(Sale).where(Sale.id == sale_id).with_for_update()
    ).first()
    if sale is None or sale.deleted_at is not None:
        raise ApiError("La venta no existe.", 404)
    _assert_store_sale(db, actor, sale)
    if sale.status == "anulada":
        raise ApiError("La venta ya está anulada.", 409)
    reason = require_text(
        data, "reason", "El motivo de la anulación", 5, 500
    )

    items = db.scalars(
        select(SaleItem).where(SaleItem.sale_id == sale.id).order_by(SaleItem.id)
    ).all()

    for item in items:
        if item.device_id is not None:
            device = db.scalars(
                select(Device).where(Device.id == item.device_id).with_for_update()
            ).first()
            if device is None or device.deleted_at is not None:
                raise ApiError("El equipo de la venta ya no existe.", 409)
            if device.status != "vendido":
                raise ApiError(
                    "El equipo no está marcado como vendido; revisa el inventario antes de anular.",
                    409,
                    {"items": f"Estado actual de {device.imei}: {device.status}."},
                )
            device.status = "en_stock"
            db.add(
                DeviceEvent(
                    device_id=device.id,
                    store_id=sale.store_id,
                    user_id=actor.id,
                    person_id=sale.person_id,
                    event_type="anulacion",
                    description=(
                        f"Anulación de la venta {sale.receipt_number}. Motivo: {reason}"
                    ),
                    sale_id=sale.id,
                    event_metadata={
                        "sale_id": sale.id,
                        "receipt_number": sale.receipt_number,
                        "reason": reason,
                    },
                )
            )
        else:
            level = _locked_level(
                db,
                store_id=sale.store_id,
                product_id=item.catalog_product_id,
            )
            if level is None:
                level = StockLevel(
                    store_id=sale.store_id,
                    catalog_product_id=item.catalog_product_id,
                    quantity=0,
                    min_quantity=0,
                )
                db.add(level)
                db.flush()
            level.quantity = int(level.quantity) + int(item.quantity)
            db.add(
                StockMovement(
                    store_id=sale.store_id,
                    catalog_product_id=item.catalog_product_id,
                    movement_type="devolucion",
                    quantity=int(item.quantity),
                    reason=f"Anulación venta {sale.receipt_number}",
                    reference_type="sale",
                    reference_id=sale.id,
                    user_id=actor.id,
                )
            )

    total = Decimal(sale.total or 0)
    payable_total = (
        total
        - Decimal(sale.debt_pending_total or 0)
        - Decimal(getattr(sale, "trade_in_total", 0) or 0)
        - Decimal(sale.deposit_total or 0)
    )
    breakdown = sale.payment_breakdown or {}
    cash_portion = _cash_portion(sale.payment_method, breakdown, payable_total)
    if cash_portion > 0:
        store = db.get(Store, sale.store_id)
        db.add(
            CashMovement(
                store_id=sale.store_id,
                user_id=actor.id,
                business_date=_business_date(db, store),
                movement_type="egreso",
                concept=f"Anulación venta {sale.receipt_number}",
                amount=cash_portion,
                payment_method="efectivo",
                reference_type="sale",
                reference_id=sale.id,
            )
        )

    if getattr(sale, "trade_in_purchase_id", None):
        trade_in_purchase = db.get(Purchase, sale.trade_in_purchase_id)
        if trade_in_purchase and trade_in_purchase.deleted_at is None:
            p_items = db.scalars(
                select(PurchaseItem).where(PurchaseItem.purchase_id == trade_in_purchase.id)
            ).all()
            for p_it in p_items:
                if p_it.device_id:
                    t_dev = db.get(Device, p_it.device_id)
                    if t_dev and t_dev.status == "en_stock":
                        t_dev.deleted_at = datetime.now(timezone.utc)
                        db.add(
                            DeviceEvent(
                                device_id=t_dev.id,
                                store_id=sale.store_id,
                                user_id=actor.id,
                                person_id=sale.person_id,
                                event_type="anulacion",
                                description=f"Anulación de retoma por cancelación de venta {sale.receipt_number}",
                                sale_id=sale.id,
                                purchase_id=trade_in_purchase.id,
                            )
                        )
            trade_in_purchase.deleted_at = datetime.now(timezone.utc)

    layaway_service.reopen_after_cancel(db, actor, sale)

    sale.status = "anulada"
    sale.cancellation_reason = reason
    sale.cancelled_by = actor.id
    sale.cancelled_at = datetime.now(timezone.utc)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="cancel_sale",
        entity_type="sale",
        entity_id=sale.id,
        store_id=sale.store_id,
        details={
            "receipt_number": sale.receipt_number,
            "reason": reason,
            "total": str(total),
        },
    )
    return serialize_sale(db, sale, include_items=True)


# ---------------------------------------------------------------------------
# Comprobante imprimible
# ---------------------------------------------------------------------------
def get_receipt_payload(
    db: Session,
    actor: User,
    sale_id: int,
    width_override: Optional[int] = None,
) -> dict:
    sale = _get_sale_row(db, sale_id)
    _assert_store_sale(db, actor, sale)
    payload = serialize_sale(db, sale, include_items=True)
    store = db.get(Store, sale.store_id)
    store_payload = serialize_store(store)

    rows = db.scalars(
        select(Setting)
        .where(
            or_(
                Setting.store_id == store.id,
                Setting.store_id.is_(None),
            )
        )
        .order_by(Setting.store_id.asc().nulls_first())
    ).all()
    settings = {row.key: row.value for row in rows}

    width = parse_optional_int(
        settings.get("ticket_width_mm"), "ticket_width_mm", 58, 80
    ) or Config.TICKET_WIDTH_MM
    if width not in (58, 80):
        width = 80
    if width_override is not None:
        if width_override not in (58, 80):
            raise ApiError(
                "El ancho del ticket debe ser 58 u 80 mm.",
                422,
                {"width": "Solo se admite 58 u 80."},
            )
        width = width_override
    regime = settings_service.tax_regime(settings.get("ticket_tax_regime"))
    timezone_name = store.timezone or Config.STORE_TIMEZONE
    tz = ZoneInfo(timezone_name)
    created_at = sale.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return {
        "sale": payload,
        "store": store_payload,
        "settings": settings,
        "ticket_width_mm": width,
        "warranty_text": settings.get("warranty_text", ""),
        "ticket_logo": settings.get("ticket_logo", ""),
        "legal_name": settings.get("ticket_legal_name", ""),
        "tax_id": settings.get("ticket_tax_id", ""),
        "tax_regime_label": settings_service.TAX_REGIMES[regime],
        "document_title": (
            "Factura de venta" if regime == "responsable" else "Recibo de garantía"
        ),
        "warranty_label": settings_service.warranty_label(
            settings_service.effective_warranty_days(db, store.id)
        ),
        "currency": settings.get("currency", "COP"),
        "created_local": created_at.astimezone(tz),
    }
