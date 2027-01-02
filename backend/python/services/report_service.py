"""Reportes de ventas, inventario, compras, mantenimientos, préstamos y caja."""

from __future__ import annotations

import csv
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO, StringIO
from typing import Any, Optional
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import Date, func, select
from sqlalchemy.orm import Session, aliased

from config import Config
from models import (
    CashClosing,
    CatalogProduct,
    Category,
    Device,
    Loan,
    LoanItem,
    MaintenanceOrder,
    Person,
    PersonalExpense,
    Purchase,
    PurchaseItem,
    RepairType,
    Sale,
    SaleItem,
    StockLevel,
    Store,
    Technician,
    User,
)
from services.store_service import resolve_store_for_actor
from utils.errors import ApiError
from utils.query import business_date_filters
from utils.serializers import aware, iso, serialize_store

PAYMENT_LABELS = {
    "efectivo": "Efectivo",
    "transferencia": "Transferencia",
    "tarjeta": "Tarjeta",
    "mixto": "Mixto",
    "retoma": "Equipos recibidos en retoma",
    "abono": "Abonos de apartados",
}
PURCHASE_TYPE_LABELS = {"usado": "Usado", "mercancia": "Mercancía"}
MAINTENANCE_STATUS_LABELS = {
    "en_servicio": "En servicio",
    "devuelto": "Devuelto",
    "cancelado": "Cancelado",
}
LOAN_STATUS_LABELS = {
    "pendiente_recepcion": "Pendiente recepción",
    "abierto": "Abierto",
    "pagado": "Pagado",
    "devuelto": "Devuelto",
    "vendido": "Vendido",
    "cancelado": "Cancelado",
}
LOAN_TYPE_LABELS = {"entre_tiendas": "Entre tiendas", "persona": "A persona"}
DEVICE_STATUS_LABELS = {
    "en_stock": "En stock",
    "apartado": "Apartado",
    "en_servicio": "En servicio",
    "prestado": "Prestado",
    "vendido": "Vendido",
}
SALES_GROUPINGS = ("day", "payment", "user", "product", "item")
REPORT_NAMES = ("sales", "inventory", "purchases", "maintenance", "loans", "cash", "personal_expenses")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _money(value: Any) -> float:
    return float(value or 0)


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _today(db: Session, timezone_name: str) -> date:
    return db.execute(
        select(func.timezone(timezone_name, func.now()).cast(Date))
    ).scalar_one()


def _store_timezone(db: Session, store_id: Optional[int]) -> str:
    if store_id is None:
        return Config.STORE_TIMEZONE
    store = db.get(Store, store_id)
    return (store.timezone if store else None) or Config.STORE_TIMEZONE


def _scope(db: Session, actor: User, store_id: Optional[int]) -> Optional[int]:
    return resolve_store_for_actor(db, actor, store_id)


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


def _range(
    db: Session,
    scope_store: Optional[int],
    date_from: Optional[str],
    date_to: Optional[str],
) -> tuple[date, date, str, date]:
    timezone_name = _store_timezone(db, scope_store)
    today = _today(db, timezone_name)
    start = _parse_date(date_from, "date_from")
    end = _parse_date(date_to, "date_to")

    if start is None and end is None:
        start = today.replace(day=1)
        end = today
    elif start is None:
        start = end.replace(day=1)
    elif end is None:
        end = today

    if start > end:
        raise ApiError("La fecha inicial no puede ser mayor que la final.", 422)
    if (end - start).days > 366:
        raise ApiError(
            "El rango de fechas no puede superar 366 días.",
            422,
            {"date_from": "Usa un rango más corto."},
        )
    return start, end, timezone_name, today


def _sale_date(sale: Sale, timezone_name: str) -> date:
    return aware(sale.created_at).astimezone(ZoneInfo(timezone_name)).date()


def _sale_payable(sale: Sale) -> Decimal:
    """Total cobrado: excluye ítems con deuda pendiente."""
    return _decimal(sale.total) - _decimal(sale.debt_pending_total)


def _sale_received(sale: Sale) -> Decimal:
    """Dinero que entró: sin la retoma ni el abono recibido antes, al apartar."""
    return _sale_payable(sale) - _decimal(sale.trade_in_total) - _decimal(sale.deposit_total)


def _transfer_portion(breakdown: dict) -> Decimal:
    return sum(
        (
            _decimal(value)
            for key, value in (breakdown or {}).items()
            if str(key).startswith("transferencia")
        ),
        Decimal("0.00"),
    )


def _cash_portion(sale: Sale) -> Decimal:
    if sale.payment_method == "efectivo":
        return _sale_received(sale)
    if sale.payment_method == "mixto":
        return _decimal((sale.payment_breakdown or {}).get("efectivo"))
    return Decimal("0.00")


def _method_portion(sale: Sale, method: str) -> Decimal:
    if sale.payment_method == method and method != "mixto":
        return _sale_received(sale)
    if sale.payment_method == "mixto":
        if method == "transferencia":
            return _transfer_portion(sale.payment_breakdown or {})
        return _decimal((sale.payment_breakdown or {}).get(method))
    return Decimal("0.00")


def _store_label(db: Session, scope_store: Optional[int]) -> str:
    if scope_store is None:
        return "Todas las tiendas"
    store = db.get(Store, scope_store)
    return store.name if store else "Tienda"


def _payload(
    *,
    report: str,
    title: str,
    db: Session,
    scope_store: Optional[int],
    start: date,
    end: date,
    summary: list[dict],
    columns: list[dict],
    rows: list[dict],
    breakdown: Optional[list[dict]] = None,
) -> dict:
    store = db.get(Store, scope_store) if scope_store is not None else None
    return {
        "report": report,
        "title": title,
        "store": serialize_store(store) if store else None,
        "scope_label": _store_label(db, scope_store),
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "summary": summary,
        "columns": columns,
        "rows": rows,
        "breakdown": breakdown or [],
    }


# ---------------------------------------------------------------------------
# Ventas
# ---------------------------------------------------------------------------
def sales_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    group_by: str = "day",
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, timezone_name, _ = _range(db, scope_store, date_from, date_to)
    group_by = (group_by or "day").strip().lower()
    if group_by not in SALES_GROUPINGS:
        raise ApiError(
            "La agrupación del reporte no es válida.",
            422,
            {"group_by": "Valores permitidos: day, payment, user, product, item."},
        )

    filters = [
        Sale.deleted_at.is_(None),
        *business_date_filters(Sale.created_at, timezone_name, start, end),
    ]
    if scope_store is not None:
        filters.append(Sale.store_id == scope_store)
    sales = db.scalars(select(Sale).where(*filters).order_by(Sale.created_at)).all()
    completed = [sale for sale in sales if sale.status == "completada"]
    cancelled = [sale for sale in sales if sale.status == "anulada"]

    subtotal = sum((_decimal(sale.subtotal) for sale in completed), Decimal("0.00"))
    discount = sum((_decimal(sale.discount) for sale in completed), Decimal("0.00"))
    total = sum((_sale_payable(sale) for sale in completed), Decimal("0.00"))
    gift_total = sum((_decimal(sale.gift_total) for sale in completed), Decimal("0.00"))
    debt_pending_total = sum(
        (_decimal(sale.debt_pending_total) for sale in completed), Decimal("0.00")
    )
    cash = sum((_cash_portion(sale) for sale in completed), Decimal("0.00"))
    transfer = sum((_method_portion(sale, "transferencia") for sale in completed), Decimal("0.00"))
    card = sum((_method_portion(sale, "tarjeta") for sale in completed), Decimal("0.00"))
    mixed = sum(
        (_sale_received(sale) for sale in completed if sale.payment_method == "mixto"),
        Decimal("0.00"),
    )
    trade_in_total = sum((_decimal(sale.trade_in_total) for sale in completed), Decimal("0.00"))
    deposit_total = sum((_decimal(sale.deposit_total) for sale in completed), Decimal("0.00"))
    cancelled_total = sum((_decimal(sale.total) for sale in cancelled), Decimal("0.00"))

    item_rows: list[Any] = []
    item_count = 0
    cost = Decimal("0.00")
    if completed:
        sale_ids = [sale.id for sale in completed]
        item_rows = db.execute(
            select(SaleItem, Device.purchase_price, CatalogProduct.cost)
            .outerjoin(Device, Device.id == SaleItem.device_id)
            .outerjoin(CatalogProduct, CatalogProduct.id == SaleItem.catalog_product_id)
            .where(SaleItem.sale_id.in_(sale_ids))
        ).all()
        for item, device_cost, product_cost in item_rows:
            quantity = int(item.quantity or 0)
            item_count += quantity
            if item.debt_pending:
                continue
            if item.device_id is not None:
                cost += _decimal(device_cost)
            else:
                cost += _decimal(product_cost) * quantity
    profit = total - cost

    daily: dict[date, dict] = {}

    def bucket(day: date) -> dict:
        return daily.setdefault(
            day,
            {
                "count": 0,
                "subtotal": Decimal("0.00"),
                "discount": Decimal("0.00"),
                "total": Decimal("0.00"),
                "gift_total": Decimal("0.00"),
                "debt_pending_total": Decimal("0.00"),
                "cash": Decimal("0.00"),
                "transfer": Decimal("0.00"),
                "card": Decimal("0.00"),
                "mixed": Decimal("0.00"),
                "trade_in_total": Decimal("0.00"),
                "deposit_total": Decimal("0.00"),
                "cancelled_count": 0,
                "cancelled_total": Decimal("0.00"),
            },
        )

    for sale in completed:
        row = bucket(_sale_date(sale, timezone_name))
        row["count"] += 1
        row["subtotal"] += _decimal(sale.subtotal)
        row["discount"] += _decimal(sale.discount)
        row["total"] += _sale_payable(sale)
        row["gift_total"] += _decimal(sale.gift_total)
        row["debt_pending_total"] += _decimal(sale.debt_pending_total)
        row["cash"] += _cash_portion(sale)
        row["transfer"] += _method_portion(sale, "transferencia")
        row["card"] += _method_portion(sale, "tarjeta")
        row["mixed"] += _sale_received(sale) if sale.payment_method == "mixto" else Decimal("0.00")
        row["trade_in_total"] += _decimal(sale.trade_in_total)
        row["deposit_total"] += _decimal(sale.deposit_total)
    for sale in cancelled:
        row = bucket(_sale_date(sale, timezone_name))
        row["cancelled_count"] += 1
        row["cancelled_total"] += _decimal(sale.total)

    by_payment: dict[str, dict] = {}
    for sale in completed:
        entry = by_payment.setdefault(
            sale.payment_method,
            {"method": sale.payment_method, "count": 0, "total": Decimal("0.00")},
        )
        entry["count"] += 1
        entry["total"] += _sale_received(sale)
    if trade_in_total:
        by_payment["retoma"] = {
            "method": "retoma",
            "count": sum(1 for sale in completed if _decimal(sale.trade_in_total)),
            "total": trade_in_total,
        }
    if deposit_total:
        by_payment["abono"] = {
            "method": "abono",
            "count": sum(1 for sale in completed if _decimal(sale.deposit_total)),
            "total": deposit_total,
        }
    breakdown = [
        {
            "label": PAYMENT_LABELS.get(method, method),
            "method": method,
            "value": _money(entry["total"]),
            "count": entry["count"],
        }
        for method, entry in sorted(
            by_payment.items(), key=lambda pair: (pair[0] in ("retoma", "abono"), pair[0])
        )
    ]

    columns: list[dict]
    rows: list[dict]
    if group_by == "payment":
        columns = [
            {"key": "payment_label", "label": "Método de pago", "format": "text"},
            {"key": "count", "label": "Ventas", "format": "number"},
            {"key": "total", "label": "Total", "format": "money"},
        ]
        rows = [
            {
                "payment_label": PAYMENT_LABELS.get(method, method),
                "count": entry["count"],
                "total": _money(entry["total"]),
            }
            for method, entry in sorted(
                by_payment.items(), key=lambda pair: (pair[0] in ("retoma", "abono"), pair[0])
            )
        ]
    elif group_by == "user":
        by_user: dict[int, dict] = {}
        for sale in completed:
            entry = by_user.setdefault(
                sale.user_id, {"user_id": sale.user_id, "count": 0, "total": Decimal("0.00")}
            )
            entry["count"] += 1
            entry["total"] += _sale_payable(sale)
        users = {
            user.id: user
            for user in db.scalars(
                select(User).where(User.id.in_(list(by_user.keys())))
            ).all()
        } if by_user else {}
        columns = [
            {"key": "user_name", "label": "Vendedor", "format": "text"},
            {"key": "count", "label": "Ventas", "format": "number"},
            {"key": "total", "label": "Total", "format": "money"},
        ]
        rows = [
            {
                "user_name": users.get(entry["user_id"]).full_name
                if users.get(entry["user_id"])
                else f"Usuario {entry['user_id']}",
                "count": entry["count"],
                "total": _money(entry["total"]),
            }
            for entry in sorted(by_user.values(), key=lambda item: item["total"], reverse=True)
        ]
    elif group_by == "product":
        by_product: dict[str, dict] = {}
        for item, _device_cost, _product_cost in item_rows:
            if item.debt_pending:
                continue
            key = item.description or "Sin descripción"
            entry = by_product.setdefault(
                key, {"description": key, "quantity": 0, "total": Decimal("0.00")}
            )
            entry["quantity"] += int(item.quantity or 0)
            entry["total"] += _decimal(item.line_total)
        columns = [
            {"key": "description", "label": "Producto o equipo", "format": "text"},
            {"key": "quantity", "label": "Cantidad", "format": "number"},
            {"key": "total", "label": "Total", "format": "money"},
        ]
        rows = [
            {
                "description": entry["description"],
                "quantity": entry["quantity"],
                "total": _money(entry["total"]),
            }
            for entry in sorted(
                by_product.values(), key=lambda item: item["total"], reverse=True
            )[:50]
        ]
    elif group_by == "item":
        # Detalle línea por línea: es el Excel completo del día, donde los
        # equipos con deuda se marcan como pendientes en vez de cobrados.
        detail = (
            db.execute(
                select(SaleItem, Sale)
                .join(Sale, Sale.id == SaleItem.sale_id)
                .where(Sale.id.in_([sale.id for sale in completed]))
                .order_by(Sale.created_at.asc(), SaleItem.id.asc())
            ).all()
            if completed
            else []
        )
        columns = [
            {"key": "date", "label": "Fecha", "format": "date"},
            {"key": "receipt_number", "label": "Remisión", "format": "text"},
            {"key": "talonario_number", "label": "Talonario", "format": "text"},
            {"key": "description", "label": "Producto o equipo", "format": "text"},
            {"key": "quantity", "label": "Cantidad", "format": "number"},
            {"key": "unit_price", "label": "Precio", "format": "money"},
            {"key": "discount", "label": "Descuento", "format": "money"},
            {"key": "total", "label": "Total", "format": "money"},
            {"key": "state", "label": "Estado del cobro", "format": "text"},
            {"key": "payment_label", "label": "Método de pago", "format": "text"},
        ]
        rows = []
        for item, sale in detail:
            if item.debt_pending:
                state = "Pendiente (deuda)"
            elif item.is_gift:
                state = "Obsequio"
            else:
                state = "Cobrado"
            rows.append(
                {
                    "date": _sale_date(sale, timezone_name).isoformat(),
                    "receipt_number": sale.receipt_number,
                    "talonario_number": sale.talonario_number or "",
                    "description": item.description,
                    "quantity": int(item.quantity or 0),
                    "unit_price": _money(item.unit_price),
                    "discount": _money(item.discount),
                    "total": _money(item.gift_value if item.is_gift else item.line_total),
                    "state": state,
                    "payment_label": ""
                    if item.debt_pending or item.is_gift
                    else PAYMENT_LABELS.get(sale.payment_method, sale.payment_method),
                }
            )
    else:
        columns = [
            {"key": "date", "label": "Fecha", "format": "date"},
            {"key": "count", "label": "Ventas", "format": "number"},
            {"key": "subtotal", "label": "Subtotal", "format": "money"},
            {"key": "discount", "label": "Descuento", "format": "money"},
            {"key": "total", "label": "Total", "format": "money"},
            {"key": "gift_total", "label": "Obsequios", "format": "money"},
            {"key": "debt_pending_total", "label": "Deuda pendiente", "format": "money"},
            {"key": "cash", "label": "Efectivo", "format": "money"},
            {"key": "transfer", "label": "Transferencia", "format": "money"},
            {"key": "card", "label": "Tarjeta", "format": "money"},
            {"key": "mixed", "label": "Mixto", "format": "money"},
            {"key": "trade_in_total", "label": "Retomas", "format": "money"},
            {"key": "deposit_total", "label": "Abonos de apartados", "format": "money"},
            {"key": "cancelled_count", "label": "Anuladas", "format": "number"},
            {"key": "cancelled_total", "label": "Valor anulado", "format": "money"},
        ]
        rows = [
            {
                "date": day.isoformat(),
                "count": entry["count"],
                "subtotal": _money(entry["subtotal"]),
                "discount": _money(entry["discount"]),
                "total": _money(entry["total"]),
                "gift_total": _money(entry["gift_total"]),
                "debt_pending_total": _money(entry["debt_pending_total"]),
                "cash": _money(entry["cash"]),
                "transfer": _money(entry["transfer"]),
                "card": _money(entry["card"]),
                "mixed": _money(entry["mixed"]),
                "trade_in_total": _money(entry["trade_in_total"]),
                "deposit_total": _money(entry["deposit_total"]),
                "cancelled_count": entry["cancelled_count"],
                "cancelled_total": _money(entry["cancelled_total"]),
            }
            for day, entry in sorted(daily.items())
        ]

    summary = [
        {"key": "sales_count", "label": "Ventas completadas", "value": len(completed), "format": "number"},
        {"key": "items_count", "label": "Ítems vendidos", "value": item_count, "format": "number"},
        {"key": "subtotal", "label": "Subtotal", "value": _money(subtotal), "format": "money"},
        {"key": "discount", "label": "Descuentos", "value": _money(discount), "format": "money"},
        {"key": "total", "label": "Total vendido", "value": _money(total), "format": "money"},
        {"key": "gift_total", "label": "Obsequios entregados", "value": _money(gift_total), "format": "money"},
        {"key": "debt_pending_total", "label": "Deuda pendiente (no cobrada)", "value": _money(debt_pending_total), "format": "money"},
        {"key": "average_ticket", "label": "Ticket promedio", "value": _money(total / len(completed)) if completed else 0, "format": "money"},
        {"key": "cash", "label": "Efectivo", "value": _money(cash), "format": "money"},
        {"key": "transfer", "label": "Transferencia", "value": _money(transfer), "format": "money"},
        {"key": "card", "label": "Tarjeta", "value": _money(card), "format": "money"},
        {"key": "mixed", "label": "Pago mixto", "value": _money(mixed), "format": "money"},
        {"key": "trade_in_total", "label": "Equipos recibidos en retoma", "value": _money(trade_in_total), "format": "money"},
        {"key": "deposit_total", "label": "Abonos de apartados", "value": _money(deposit_total), "format": "money"},
        {"key": "cost", "label": "Costo estimado", "value": _money(cost), "format": "money"},
        {"key": "profit", "label": "Utilidad estimada", "value": _money(profit), "format": "money"},
        {"key": "cancelled_count", "label": "Ventas anuladas", "value": len(cancelled), "format": "number"},
        {"key": "cancelled_total", "label": "Valor anulado", "value": _money(cancelled_total), "format": "money"},
    ]
    return _payload(
        report="sales",
        title="Reporte de ventas",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Inventario
# ---------------------------------------------------------------------------
def inventory_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, _timezone_name, _ = _range(db, scope_store, date_from, date_to)

    device_filters = [Device.deleted_at.is_(None)]
    if scope_store is not None:
        device_filters.append(Device.store_id == scope_store)
    device_rows = db.execute(
        select(
            Device.store_id,
            Device.status,
            func.count(Device.id),
            func.coalesce(func.sum(Device.purchase_price), 0),
            func.coalesce(func.sum(Device.sale_price), 0),
        )
        .where(*device_filters)
        .group_by(Device.store_id, Device.status)
    ).all()

    by_status: dict[str, int] = {}
    devices_cost = Decimal("0.00")
    devices_value = Decimal("0.00")
    per_store: dict[int, dict] = {}
    for store_key, status, count, cost, value in device_rows:
        count = int(count or 0)
        by_status[status] = by_status.get(status, 0) + count
        entry = per_store.setdefault(
            int(store_key),
            {
                "devices_in_stock": 0,
                "products_units": 0,
                "low_stock": 0,
                "inventory_cost": Decimal("0.00"),
                "inventory_value": Decimal("0.00"),
            },
        )
        if status == "en_stock":
            entry["devices_in_stock"] += count
        # El apartado sigue siendo inventario hasta que se entrega.
        if status in ("en_stock", "apartado"):
            devices_cost += _decimal(cost)
            devices_value += _decimal(value)
            entry["inventory_cost"] += _decimal(cost)
            entry["inventory_value"] += _decimal(value)

    level_filters = [CatalogProduct.deleted_at.is_(None)]
    if scope_store is not None:
        level_filters.append(StockLevel.store_id == scope_store)
    levels = db.execute(
        select(StockLevel, CatalogProduct, Category, Store)
        .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
        .join(Category, Category.id == CatalogProduct.category_id)
        .join(Store, Store.id == StockLevel.store_id)
        .where(*level_filters)
        .order_by(Store.name, CatalogProduct.name)
    ).all()

    products_units = 0
    low_stock_count = 0
    products_cost = Decimal("0.00")
    products_value = Decimal("0.00")
    product_ids: set[int] = set()
    product_rows: list[dict] = []
    for level, product, category, store in levels:
        quantity = int(level.quantity or 0)
        minimum = int(level.min_quantity or 0)
        low = bool(minimum > 0 and quantity <= minimum)
        cost_total = _decimal(product.cost) * quantity
        value_total = _decimal(product.suggested_price) * quantity
        products_units += quantity
        product_ids.add(product.id)
        if low:
            low_stock_count += 1
        products_cost += cost_total
        products_value += value_total
        entry = per_store.setdefault(
            int(store.id),
            {
                "devices_in_stock": 0,
                "products_units": 0,
                "low_stock": 0,
                "inventory_cost": Decimal("0.00"),
                "inventory_value": Decimal("0.00"),
            },
        )
        entry["products_units"] += quantity
        if low:
            entry["low_stock"] += 1
        entry["inventory_cost"] += cost_total
        entry["inventory_value"] += value_total
        product_rows.append(
            {
                "store_name": store.name,
                "product_name": product.name,
                "brand": product.brand,
                "sku": product.sku,
                "category_name": category.name,
                "quantity": quantity,
                "min_quantity": minimum,
                "low_stock": low,
                "cost": _money(product.cost),
                "suggested_price": _money(product.suggested_price),
                "cost_total": _money(cost_total),
                "value_total": _money(value_total),
            }
        )

    stores = {
        store.id: store
        for store in db.scalars(select(Store).where(Store.deleted_at.is_(None))).all()
    }
    summary = [
        {"key": "devices_total", "label": "Equipos registrados", "value": sum(by_status.values()), "format": "number"},
        {"key": "devices_in_stock", "label": "Equipos en stock", "value": by_status.get("en_stock", 0), "format": "number"},
        {"key": "devices_layaway", "label": "Apartados", "value": by_status.get("apartado", 0), "format": "number"},
        {"key": "devices_in_service", "label": "En servicio", "value": by_status.get("en_servicio", 0), "format": "number"},
        {"key": "devices_loaned", "label": "Prestados", "value": by_status.get("prestado", 0), "format": "number"},
        {"key": "devices_sold", "label": "Vendidos", "value": by_status.get("vendido", 0), "format": "number"},
        {"key": "products_units", "label": "Unidades de productos", "value": products_units, "format": "number"},
        {"key": "low_stock", "label": "Productos bajo mínimo", "value": low_stock_count, "format": "number"},
        {"key": "inventory_cost", "label": "Costo del inventario", "value": _money(devices_cost + products_cost), "format": "money"},
        {"key": "inventory_value", "label": "Valor de venta", "value": _money(devices_value + products_value), "format": "money"},
    ]
    breakdown = [
        {
            "label": DEVICE_STATUS_LABELS.get(status, status),
            "method": status,
            "value": count,
            "count": count,
        }
        for status, count in sorted(by_status.items())
    ]

    if scope_store is not None:
        columns = [
            {"key": "product_name", "label": "Producto", "format": "text"},
            {"key": "sku", "label": "SKU", "format": "text"},
            {"key": "category_name", "label": "Categoría", "format": "text"},
            {"key": "quantity", "label": "Cantidad", "format": "number"},
            {"key": "min_quantity", "label": "Mínimo", "format": "number"},
            {"key": "low_stock", "label": "Bajo mínimo", "format": "boolean"},
            {"key": "cost", "label": "Costo unitario", "format": "money"},
            {"key": "suggested_price", "label": "Precio", "format": "money"},
            {"key": "cost_total", "label": "Costo total", "format": "money"},
            {"key": "value_total", "label": "Valor total", "format": "money"},
        ]
        rows = product_rows
    else:
        columns = [
            {"key": "store_name", "label": "Tienda", "format": "text"},
            {"key": "devices_in_stock", "label": "Equipos en stock", "format": "number"},
            {"key": "products_units", "label": "Unidades", "format": "number"},
            {"key": "low_stock", "label": "Bajo mínimo", "format": "number"},
            {"key": "inventory_cost", "label": "Costo", "format": "money"},
            {"key": "inventory_value", "label": "Valor de venta", "format": "money"},
        ]
        rows = [
            {
                "store_name": stores.get(store_key).name if stores.get(store_key) else f"Tienda {store_key}",
                "devices_in_stock": entry["devices_in_stock"],
                "products_units": entry["products_units"],
                "low_stock": entry["low_stock"],
                "inventory_cost": _money(entry["inventory_cost"]),
                "inventory_value": _money(entry["inventory_value"]),
            }
            for store_key, entry in sorted(
                per_store.items(),
                key=lambda item: stores.get(item[0]).name if stores.get(item[0]) else "",
            )
        ]

    return _payload(
        report="inventory",
        title="Reporte de inventario",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Compras de usados
# ---------------------------------------------------------------------------
def purchases_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, timezone_name, _ = _range(db, scope_store, date_from, date_to)

    filters = [
        Purchase.deleted_at.is_(None),
        *business_date_filters(Purchase.created_at, timezone_name, start, end),
    ]
    if scope_store is not None:
        filters.append(Purchase.store_id == scope_store)
    purchases = db.execute(
        select(Purchase, Person, User, Store)
        .outerjoin(Person, Person.id == Purchase.person_id)
        .join(User, User.id == Purchase.user_id)
        .join(Store, Store.id == Purchase.store_id)
        .where(*filters)
        .order_by(Purchase.created_at)
    ).all()

    ids = [purchase.id for purchase, *_ in purchases]
    item_counts: dict[int, int] = {}
    if ids:
        for purchase_id, quantity in db.execute(
            select(PurchaseItem.purchase_id, func.coalesce(func.sum(PurchaseItem.quantity), 0))
            .where(PurchaseItem.purchase_id.in_(ids))
            .group_by(PurchaseItem.purchase_id)
        ).all():
            item_counts[int(purchase_id)] = int(quantity or 0)

    total = sum((_decimal(purchase.total) for purchase, *_ in purchases), Decimal("0.00"))
    used_count = sum(1 for purchase, *_ in purchases if purchase.purchase_type == "usado")
    merchandise_count = sum(1 for purchase, *_ in purchases if purchase.purchase_type == "mercancia")
    by_type: dict[str, int] = {}
    rows = []
    for purchase, person, user, store in purchases:
        by_type[purchase.purchase_type] = by_type.get(purchase.purchase_type, 0) + 1
        rows.append(
            {
                "date": iso(purchase.created_at),
                "person_name": f"{person.first_name} {person.last_name}" if person else "Sin persona",
                "purchase_type": purchase.purchase_type,
                "purchase_type_label": PURCHASE_TYPE_LABELS.get(purchase.purchase_type, purchase.purchase_type),
                "items": item_counts.get(purchase.id, 0),
                "total": _money(purchase.total),
                "payment_method": purchase.payment_method,
                "payment_label": PAYMENT_LABELS.get(purchase.payment_method, purchase.payment_method),
                "user_name": user.full_name,
                "store_name": store.name,
            }
        )

    summary = [
        {"key": "purchases_count", "label": "Compras", "value": len(purchases), "format": "number"},
        {"key": "total", "label": "Total comprado", "value": _money(total), "format": "money"},
        {"key": "used_count", "label": "De usados", "value": used_count, "format": "number"},
        {"key": "merchandise_count", "label": "De mercancía", "value": merchandise_count, "format": "number"},
    ]
    breakdown = [
        {
            "label": PURCHASE_TYPE_LABELS.get(key, key),
            "method": key,
            "value": count,
            "count": count,
        }
        for key, count in sorted(by_type.items())
    ]
    columns = [
        {"key": "date", "label": "Fecha", "format": "date"},
        {"key": "person_name", "label": "Persona", "format": "text"},
        {"key": "purchase_type_label", "label": "Tipo", "format": "text"},
        {"key": "items", "label": "Ítems", "format": "number"},
        {"key": "total", "label": "Total", "format": "money"},
        {"key": "payment_label", "label": "Pago", "format": "text"},
        {"key": "user_name", "label": "Registró", "format": "text"},
        {"key": "store_name", "label": "Tienda", "format": "text"},
    ]
    return _payload(
        report="purchases",
        title="Reporte de compras",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Mantenimientos
# ---------------------------------------------------------------------------
def maintenance_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, timezone_name, _ = _range(db, scope_store, date_from, date_to)

    filters = [
        *business_date_filters(MaintenanceOrder.sent_at, timezone_name, start, end),
    ]
    if scope_store is not None:
        filters.append(MaintenanceOrder.store_id == scope_store)
    orders = db.execute(
        select(MaintenanceOrder, Device, Store, Technician, RepairType)
        .join(Device, Device.id == MaintenanceOrder.device_id)
        .join(Store, Store.id == MaintenanceOrder.store_id)
        .join(Technician, Technician.id == MaintenanceOrder.technician_id)
        .join(RepairType, RepairType.id == MaintenanceOrder.repair_type_id)
        .where(*filters)
        .order_by(MaintenanceOrder.sent_at)
    ).all()

    now = datetime.now(timezone.utc)
    by_status: dict[str, int] = {}
    cost = Decimal("0.00")
    overdue_count = 0
    rows = []
    for order, device, store, technician, repair_type in orders:
        by_status[order.status] = by_status.get(order.status, 0) + 1
        due_at = aware(order.due_at)
        postponed_until = aware(order.postponed_until)
        overdue = bool(
            order.status == "en_servicio"
            and due_at is not None
            and due_at < now
            and (postponed_until is None or postponed_until <= now)
        )
        if overdue:
            overdue_count += 1
        if order.status == "devuelto":
            cost += _decimal(order.cost)
        rows.append(
            {
                "date": iso(order.sent_at),
                "device": f"{device.brand} {device.model}",
                "imei": device.imei,
                "store_name": store.name,
                "technician_name": technician.name,
                "repair_type_name": repair_type.name,
                "status": order.status,
                "status_label": MAINTENANCE_STATUS_LABELS.get(order.status, order.status),
                "due_at": iso(order.due_at),
                "returned_at": iso(order.returned_at),
                "cost": _money(order.cost),
                "overdue": overdue,
            }
        )

    summary = [
        {"key": "orders", "label": "Órdenes", "value": len(orders), "format": "number"},
        {"key": "active", "label": "En servicio", "value": by_status.get("en_servicio", 0), "format": "number"},
        {"key": "overdue", "label": "Vencidas", "value": overdue_count, "format": "number"},
        {"key": "returned", "label": "Devueltas", "value": by_status.get("devuelto", 0), "format": "number"},
        {"key": "cancelled", "label": "Canceladas", "value": by_status.get("cancelado", 0), "format": "number"},
        {"key": "cost", "label": "Costo de reparaciones", "value": _money(cost), "format": "money"},
    ]
    breakdown = [
        {
            "label": MAINTENANCE_STATUS_LABELS.get(key, key),
            "method": key,
            "value": count,
            "count": count,
        }
        for key, count in sorted(by_status.items())
    ]
    columns = [
        {"key": "date", "label": "Enviado", "format": "date"},
        {"key": "device", "label": "Equipo", "format": "text"},
        {"key": "imei", "label": "IMEI", "format": "text"},
        {"key": "store_name", "label": "Tienda", "format": "text"},
        {"key": "technician_name", "label": "Técnico", "format": "text"},
        {"key": "repair_type_name", "label": "Reparación", "format": "text"},
        {"key": "status_label", "label": "Estado", "format": "text"},
        {"key": "due_at", "label": "Vence", "format": "date"},
        {"key": "returned_at", "label": "Devuelto", "format": "date"},
        {"key": "cost", "label": "Costo", "format": "money"},
        {"key": "overdue", "label": "Vencida", "format": "boolean"},
    ]
    return _payload(
        report="maintenance",
        title="Reporte de mantenimientos",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Préstamos
# ---------------------------------------------------------------------------
def loans_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, timezone_name, _ = _range(db, scope_store, date_from, date_to)

    filters = [
        *business_date_filters(Loan.loan_date, timezone_name, start, end),
    ]
    origin = aliased(Store)
    destination = aliased(Store)
    if scope_store is not None:
        filters.append(
            (Loan.origin_store_id == scope_store)
            | (Loan.destination_store_id == scope_store)
        )
    loans = db.execute(
        select(Loan, Person, origin, destination)
        .outerjoin(Person, Person.id == Loan.person_id)
        .join(origin, origin.id == Loan.origin_store_id)
        .outerjoin(destination, destination.id == Loan.destination_store_id)
        .where(*filters)
        .order_by(Loan.loan_date)
    ).all()

    ids = [loan.id for loan, *_ in loans]
    item_counts: dict[int, int] = {}
    if ids:
        for loan_id, quantity in db.execute(
            select(LoanItem.loan_id, func.coalesce(func.sum(LoanItem.quantity), 0))
            .where(LoanItem.loan_id.in_(ids))
            .group_by(LoanItem.loan_id)
        ).all():
            item_counts[int(loan_id)] = int(quantity or 0)

    now = datetime.now(timezone.utc)
    by_status: dict[str, int] = {}
    overdue_count = 0
    active_count = 0
    pending_total = 0.0
    paid_total = 0.0
    rows = []
    for loan, person, origin_store, destination_store in loans:
        by_status[loan.status] = by_status.get(loan.status, 0) + 1
        active = loan.status in ("pendiente_recepcion", "abierto")
        if active:
            active_count += 1
        days_open = max(0, (now - aware(loan.loan_date)).days)
        due_dt = aware(loan.due_date) if loan.due_date else None
        if active and loan.loan_type == "persona" and due_dt is not None:
            overdue = now >= due_dt
        else:
            overdue = bool(active and days_open >= Config.LOAN_ALERT_DAYS)
        if overdue:
            overdue_count += 1
        total = float(loan.total or 0)
        if active and loan.loan_type == "persona":
            pending_total += total
        if loan.status == "pagado":
            paid_total += total
        person_name = (
            f"{person.first_name} {person.last_name}" if person else "Traslado entre tiendas"
        )
        rows.append(
            {
                "date": iso(loan.loan_date),
                "loan_type": loan.loan_type,
                "loan_type_label": LOAN_TYPE_LABELS.get(loan.loan_type, loan.loan_type),
                "person_name": person_name,
                "origin_store": origin_store.name,
                "destination_store": destination_store.name if destination_store else "—",
                "status": loan.status,
                "status_label": LOAN_STATUS_LABELS.get(loan.status, loan.status),
                "items": item_counts.get(loan.id, 0),
                "term_days": loan.term_days,
                "due_date": iso(loan.due_date),
                "total": total,
                "paid_at": iso(loan.paid_at),
                "days_open": days_open,
                "overdue": overdue,
            }
        )

    summary = [
        {"key": "loans", "label": "Préstamos", "value": len(loans), "format": "number"},
        {"key": "active", "label": "Activos", "value": active_count, "format": "number"},
        {"key": "overdue", "label": "Vencidos", "value": overdue_count, "format": "number"},
        {"key": "pending_total", "label": "Por cobrar", "value": round(pending_total, 2), "format": "currency"},
        {"key": "paid", "label": "Pagados", "value": by_status.get("pagado", 0), "format": "number"},
        {"key": "paid_total", "label": "Cobrado", "value": round(paid_total, 2), "format": "currency"},
        {"key": "returned", "label": "Devueltos", "value": by_status.get("devuelto", 0), "format": "number"},
        {"key": "cancelled", "label": "Cancelados", "value": by_status.get("cancelado", 0), "format": "number"},
        {"key": "alert_days", "label": "Días para alertar", "value": Config.LOAN_ALERT_DAYS, "format": "number"},
    ]
    breakdown = [
        {
            "label": LOAN_STATUS_LABELS.get(key, key),
            "method": key,
            "value": count,
            "count": count,
        }
        for key, count in sorted(by_status.items())
    ]
    columns = [
        {"key": "date", "label": "Fecha", "format": "date"},
        {"key": "loan_type_label", "label": "Tipo", "format": "text"},
        {"key": "person_name", "label": "Persona", "format": "text"},
        {"key": "origin_store", "label": "Origen", "format": "text"},
        {"key": "destination_store", "label": "Destino", "format": "text"},
        {"key": "status_label", "label": "Estado", "format": "text"},
        {"key": "items", "label": "Ítems", "format": "number"},
        {"key": "term_days", "label": "Plazo (días)", "format": "number"},
        {"key": "due_date", "label": "Vence", "format": "date"},
        {"key": "total", "label": "Total", "format": "currency"},
        {"key": "days_open", "label": "Días abierto", "format": "number"},
        {"key": "overdue", "label": "Vencido", "format": "boolean"},
    ]
    return _payload(
        report="loans",
        title="Reporte de préstamos",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Caja
# ---------------------------------------------------------------------------
def cash_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, _timezone_name, _ = _range(db, scope_store, date_from, date_to)

    filters = [
        CashClosing.business_date >= start,
        CashClosing.business_date <= end,
    ]
    if scope_store is not None:
        filters.append(CashClosing.store_id == scope_store)
    closings = db.execute(
        select(CashClosing, Store)
        .join(Store, Store.id == CashClosing.store_id)
        .where(*filters)
        .order_by(CashClosing.business_date, Store.name)
    ).all()

    sales_total = Decimal("0.00")
    expected_total = Decimal("0.00")
    counted_total = Decimal("0.00")
    difference_total = Decimal("0.00")
    reopened = 0
    rows = []
    for closing, store in closings:
        sales_total += _decimal(closing.sales_total)
        expected_total += _decimal(closing.expected_cash)
        counted_total += _decimal(closing.counted_cash)
        difference_total += _decimal(closing.difference)
        if closing.status == "reabierta":
            reopened += 1
        rows.append(
            {
                "business_date": closing.business_date.isoformat(),
                "store_name": store.name,
                "opening_amount": _money(closing.opening_amount),
                "sales_cash": _money(closing.sales_cash),
                "sales_transfer": _money(closing.sales_transfer),
                "sales_card": _money(closing.sales_card),
                "sales_mixed": _money(closing.sales_mixed),
                "sales_total": _money(closing.sales_total),
                "other_income": _money(closing.other_income),
                "expenses": _money(closing.expenses),
                "expected_cash": _money(closing.expected_cash),
                "counted_cash": _money(closing.counted_cash),
                "difference": _money(closing.difference),
                "status": closing.status,
                "status_label": "Reabierta" if closing.status == "reabierta" else "Cerrada",
            }
        )

    summary = [
        {"key": "closings", "label": "Cierres", "value": len(closings), "format": "number"},
        {"key": "sales_total", "label": "Ventas del periodo", "value": _money(sales_total), "format": "money"},
        {"key": "expected_total", "label": "Efectivo esperado", "value": _money(expected_total), "format": "money"},
        {"key": "counted_total", "label": "Efectivo contado", "value": _money(counted_total), "format": "money"},
        {"key": "difference_total", "label": "Diferencia", "value": _money(difference_total), "format": "money"},
        {"key": "reopened", "label": "Cajas reabiertas", "value": reopened, "format": "number"},
    ]
    breakdown = [
        {"label": "Cerradas", "method": "cerrada", "value": len(closings) - reopened, "count": len(closings) - reopened},
        {"label": "Reabiertas", "method": "reabierta", "value": reopened, "count": reopened},
    ]
    columns = [
        {"key": "business_date", "label": "Fecha", "format": "date"},
        {"key": "store_name", "label": "Tienda", "format": "text"},
        {"key": "opening_amount", "label": "Apertura", "format": "money"},
        {"key": "sales_cash", "label": "Ventas efectivo", "format": "money"},
        {"key": "sales_transfer", "label": "Transferencia", "format": "money"},
        {"key": "sales_card", "label": "Tarjeta", "format": "money"},
        {"key": "sales_mixed", "label": "Mixto", "format": "money"},
        {"key": "sales_total", "label": "Ventas totales", "format": "money"},
        {"key": "other_income", "label": "Otros ingresos", "format": "money"},
        {"key": "expenses", "label": "Egresos", "format": "money"},
        {"key": "expected_cash", "label": "Esperado", "format": "money"},
        {"key": "counted_cash", "label": "Contado", "format": "money"},
        {"key": "difference", "label": "Diferencia", "format": "money"},
        {"key": "status_label", "label": "Estado", "format": "text"},
    ]
    return _payload(
        report="cash",
        title="Reporte de caja",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Gastos personales (aislado del negocio)
# ---------------------------------------------------------------------------
def personal_expenses_report(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user_id: Optional[int] = None,
    affects_plante: Optional[bool] = None,
) -> dict:
    scope_store = _scope(db, actor, store_id)
    start, end, _timezone_name, _ = _range(db, scope_store, date_from, date_to)

    filters = [
        PersonalExpense.expense_date >= start,
        PersonalExpense.expense_date <= end,
        PersonalExpense.deleted_at.is_(None),
    ]
    if scope_store is not None:
        filters.append(PersonalExpense.store_id == scope_store)
    if user_id is not None:
        filters.append(PersonalExpense.user_id == user_id)
    if affects_plante is not None:
        filters.append(PersonalExpense.affects_plante.is_(affects_plante))
    if actor.role not in ("superadministrador", "administrador"):
        filters.append(PersonalExpense.user_id == actor.id)

    query = (
        select(PersonalExpense, Store, User)
        .join(Store, Store.id == PersonalExpense.store_id)
        .join(User, User.id == PersonalExpense.user_id)
        .where(*filters)
        .order_by(PersonalExpense.expense_date.desc(), PersonalExpense.id.desc())
    )
    records = db.execute(query).all()

    total_amount = Decimal("0.00")
    affects_amount = Decimal("0.00")
    non_affects_amount = Decimal("0.00")
    rows = []

    for expense, store, user in records:
        amt = _decimal(expense.amount)
        total_amount += amt
        if expense.affects_plante:
            affects_amount += amt
        else:
            non_affects_amount += amt

        exp_type = getattr(expense, "expense_type", "gasto") or "gasto"
        paid = float(expense.paid_amount or 0)
        tot = float(expense.amount or 0)
        bal = max(0.0, tot - paid) if exp_type == "deuda" else 0.0
        st = getattr(expense, "status", None) or ("pagado" if exp_type == "gasto" else ("pagada" if bal == 0 else "pendiente"))

        rows.append(
            {
                "id": expense.id,
                "expense_date": expense.expense_date.isoformat(),
                "store_id": store.id,
                "store_name": store.name,
                "user_id": user.id,
                "user_name": user.full_name or user.email,
                "description": expense.description,
                "observation": expense.observation or "",
                "capital_type": expense.capital_type,
                "capital_type_label": "Equipos" if expense.capital_type == "equipos" else "Accesorios",
                "expense_type": exp_type,
                "expense_type_label": "Deuda" if exp_type == "deuda" else "Gasto",
                "creditor_name": getattr(expense, "creditor_name", "") or "",
                "paid_amount": _money(paid),
                "balance": _money(bal),
                "status": st,
                "affects_plante": bool(expense.affects_plante),
                "affects_plante_label": "Resta del plante" if expense.affects_plante else "No afecta",
                "amount": _money(expense.amount),
            }
        )

    summary = [
        {
            "key": "total_amount",
            "label": "Total gastos del negocio",
            "value": _money(total_amount),
            "format": "money",
        },
        {
            "key": "affects_amount",
            "label": "Restan al plante",
            "value": _money(affects_amount),
            "format": "money",
        },
        {
            "key": "non_affects_amount",
            "label": "No restan al plante",
            "value": _money(non_affects_amount),
            "format": "money",
        },
        {
            "key": "count",
            "label": "Total registros",
            "value": len(rows),
            "format": "number",
        },
    ]

    breakdown = [
        {
            "label": "Resta del plante",
            "method": "affects",
            "value": _money(affects_amount),
            "count": sum(1 for r in rows if r["affects_plante"]),
        },
        {
            "label": "No afecta",
            "method": "no_affects",
            "value": _money(non_affects_amount),
            "count": sum(1 for r in rows if not r["affects_plante"]),
        },
    ]

    columns = [
        {"key": "expense_date", "label": "Fecha", "format": "date"},
        {"key": "expense_type_label", "label": "Tipo", "format": "text"},
        {"key": "store_name", "label": "Tienda", "format": "text"},
        {"key": "user_name", "label": "Registró", "format": "text"},
        {"key": "description", "label": "Descripción / Concepto", "format": "text"},
        {"key": "creditor_name", "label": "Acreedor", "format": "text"},
        {"key": "observation", "label": "Observación", "format": "text"},
        {"key": "capital_type_label", "label": "Plante", "format": "text"},
        {"key": "affects_plante_label", "label": "Efecto", "format": "text"},
        {"key": "amount", "label": "Valor Total", "format": "money"},
        {"key": "paid_amount", "label": "Abonado", "format": "money"},
        {"key": "balance", "label": "Saldo", "format": "money"},
        {"key": "status", "label": "Estado", "format": "text"},
    ]

    return _payload(
        report="personal_expenses",
        title="Reporte de gastos del negocio",
        db=db,
        scope_store=scope_store,
        start=start,
        end=end,
        summary=summary,
        columns=columns,
        rows=rows,
        breakdown=breakdown,
    )


# ---------------------------------------------------------------------------
# Exportación
# ---------------------------------------------------------------------------
def _build_report(
    db: Session,
    actor: User,
    report: str,
    *,
    store_id: Optional[int],
    date_from: Optional[str],
    date_to: Optional[str],
    group_by: str,
    affects_plante: Optional[bool] = None,
) -> dict:
    if report == "sales":
        return sales_report(
            db,
            actor,
            store_id=store_id,
            date_from=date_from,
            date_to=date_to,
            group_by=group_by,
        )
    if report == "inventory":
        return inventory_report(
            db, actor, store_id=store_id, date_from=date_from, date_to=date_to
        )
    if report == "purchases":
        return purchases_report(
            db, actor, store_id=store_id, date_from=date_from, date_to=date_to
        )
    if report == "maintenance":
        return maintenance_report(
            db, actor, store_id=store_id, date_from=date_from, date_to=date_to
        )
    if report == "loans":
        return loans_report(
            db, actor, store_id=store_id, date_from=date_from, date_to=date_to
        )
    if report == "cash":
        return cash_report(
            db, actor, store_id=store_id, date_from=date_from, date_to=date_to
        )
    if report == "personal_expenses":
        return personal_expenses_report(
            db,
            actor,
            store_id=store_id,
            date_from=date_from,
            date_to=date_to,
            affects_plante=affects_plante,
        )
    raise ApiError(
        "El reporte solicitado no es válido.",
        422,
        {"report": "Valores permitidos: " + ", ".join(REPORT_NAMES) + "."},
    )


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_text(text: str) -> str:
    """Evita que un texto se interprete como fórmula en CSV/Excel."""
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def _cell(value: Any, fmt: str) -> Any:
    if value is None:
        return ""
    if fmt == "money":
        return round(float(value), 2)
    if fmt == "number":
        return int(value) if float(value).is_integer() else float(value)
    if fmt == "boolean":
        return "Sí" if value else "No"
    if fmt == "date":
        if isinstance(value, str):
            if len(value) == 10:
                return value
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M")
            except ValueError:
                return value
        return value
    return _safe_text(str(value))


def _csv_bytes(payload: dict) -> bytes:
    buffer = StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow([payload["title"]])
    writer.writerow(["Tienda", payload["scope_label"]])
    writer.writerow(["Desde", payload["date_from"], "Hasta", payload["date_to"]])
    writer.writerow([])
    writer.writerow([column["label"] for column in payload["columns"]])
    for row in payload["rows"]:
        writer.writerow(
            [
                _cell(row.get(column["key"]), column["format"])
                for column in payload["columns"]
            ]
        )
    writer.writerow([])
    writer.writerow(["Resumen", "Valor"])
    for item in payload["summary"]:
        writer.writerow([item["label"], _cell(item["value"], item["format"])])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def _xlsx_bytes(payload: dict) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = payload["title"][:31]

    sheet["A1"] = payload["title"]
    sheet["A1"].font = Font(bold=True, size=14)
    sheet["A2"] = "Tienda"
    sheet["B2"] = payload["scope_label"]
    sheet["A3"] = "Desde"
    sheet["B3"] = payload["date_from"]
    sheet["C3"] = "Hasta"
    sheet["D3"] = payload["date_to"]

    header_row = 5
    for index, column in enumerate(payload["columns"], start=1):
        cell = sheet.cell(row=header_row, column=index, value=column["label"])
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="B31222")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.column_dimensions[get_column_letter(index)].width = max(
            12, min(34, len(column["label"]) + 4)
        )

    for row_index, row in enumerate(payload["rows"], start=header_row + 1):
        for column_index, column in enumerate(payload["columns"], start=1):
            cell = sheet.cell(
                row=row_index,
                column=column_index,
                value=_cell(row.get(column["key"]), column["format"]),
            )
            if column["format"] == "money":
                cell.number_format = "#,##0.00"
            elif column["format"] == "number":
                cell.number_format = "#,##0"
    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)

    summary_start = header_row + len(payload["rows"]) + 3
    sheet.cell(row=summary_start, column=1, value="Resumen").font = Font(bold=True)
    sheet.cell(row=summary_start, column=2, value="Valor").font = Font(bold=True)
    for offset, item in enumerate(payload["summary"], start=1):
        sheet.cell(row=summary_start + offset, column=1, value=item["label"])
        cell = sheet.cell(
            row=summary_start + offset,
            column=2,
            value=_cell(item["value"], item["format"]),
        )
        if item["format"] == "money":
            cell.number_format = "#,##0.00"
        elif item["format"] == "number":
            cell.number_format = "#,##0"

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_report(
    db: Session,
    actor: User,
    *,
    report: str,
    file_format: str,
    store_id: Optional[int],
    date_from: Optional[str],
    date_to: Optional[str],
    group_by: str = "day",
    affects_plante: Optional[bool] = None,
) -> tuple[bytes, str, str]:
    report = (report or "").strip().lower()
    file_format = (file_format or "xlsx").strip().lower()
    if report not in REPORT_NAMES:
        raise ApiError(
            "El reporte solicitado no es válido.",
            422,
            {"report": "Valores permitidos: " + ", ".join(REPORT_NAMES) + "."},
        )
    if file_format not in ("csv", "xlsx"):
        raise ApiError(
            "El formato de exportación no es válido.",
            422,
            {"format": "Valores permitidos: csv, xlsx."},
        )

    payload = _build_report(
        db,
        actor,
        report,
        store_id=store_id,
        date_from=date_from,
        date_to=date_to,
        group_by=group_by,
        affects_plante=affects_plante,
    )
    content = _csv_bytes(payload) if file_format == "csv" else _xlsx_bytes(payload)
    mimetype = (
        "text/csv; charset=utf-8"
        if file_format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    filename = f"monster_{report}_{payload['date_from']}_{payload['date_to']}.{file_format}"
    return content, mimetype, filename
