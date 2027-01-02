"""Dashboard: indicadores del día, tendencia, inventario y alertas."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import Date, func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import (
    CatalogProduct,
    Device,
    Loan,
    MaintenanceOrder,
    Sale,
    SaleItem,
    StockLevel,
    Store,
    User,
)
from services import alert_service, cash_service
from services.store_service import resolve_store_for_actor
from utils.permissions import has_permission
from utils.query import business_date_filters
from utils.serializers import aware, serialize_store

DEVICE_STATUS_LABELS = {
    "en_stock": "En stock",
    "apartado": "Apartado",
    "en_servicio": "En servicio",
    "prestado": "Prestado",
    "vendido": "Vendido",
}
PAYMENT_LABELS = {
    "efectivo": "Efectivo",
    "transferencia": "Transferencia",
    "tarjeta": "Tarjeta",
    "mixto": "Mixto",
    "retoma": "Equipos recibidos en retoma",
    "abono": "Abonos de apartados",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(db: Session, timezone_name: str) -> date:
    return db.execute(
        select(func.timezone(timezone_name, func.now()).cast(Date))
    ).scalar_one()


def _sale_date(sale: Sale, timezone_name: str) -> date:
    return aware(sale.created_at).astimezone(ZoneInfo(timezone_name)).date()


def _decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _month_cost(db: Session, sale_ids: list[int]) -> Decimal:
    if not sale_ids:
        return Decimal("0.00")
    rows = db.execute(
        select(SaleItem, Device.purchase_price, CatalogProduct.cost)
        .outerjoin(Device, Device.id == SaleItem.device_id)
        .outerjoin(CatalogProduct, CatalogProduct.id == SaleItem.catalog_product_id)
        .where(SaleItem.sale_id.in_(sale_ids))
    ).all()
    cost = Decimal("0.00")
    for item, device_cost, product_cost in rows:
        if item.device_id is not None:
            cost += _decimal(device_cost)
        else:
            cost += _decimal(product_cost) * int(item.quantity or 0)
    return cost


def get_dashboard(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    days: int = 7,
) -> dict:
    days = max(1, min(int(days or 7), 31))
    scope_store = resolve_store_for_actor(db, actor, store_id)
    store = db.get(Store, scope_store) if scope_store is not None else None
    timezone_name = (store.timezone if store else None) or Config.STORE_TIMEZONE
    today = _today(db, timezone_name)
    month_start = today.replace(day=1)
    trend_start = today - timedelta(days=days - 1)
    fetch_start = min(month_start, trend_start)
    include_costs = actor.role in ("superadministrador", "administrador")

    filters = [
        Sale.deleted_at.is_(None),
        *business_date_filters(Sale.created_at, timezone_name, fetch_start, today),
    ]
    if scope_store is not None:
        filters.append(Sale.store_id == scope_store)
    sales = db.scalars(select(Sale).where(*filters).order_by(Sale.created_at)).all()
    completed = [sale for sale in sales if sale.status == "completada"]
    cancelled = [sale for sale in sales if sale.status == "anulada"]

    today_sales = [sale for sale in completed if _sale_date(sale, timezone_name) == today]
    month_sales = [
        sale for sale in completed if _sale_date(sale, timezone_name) >= month_start
    ]
    today_total = sum((_decimal(sale.total) for sale in today_sales), Decimal("0.00"))
    today_cash = sum((cash_service._cash_portion(sale) for sale in today_sales), Decimal("0.00"))
    month_total = sum((_decimal(sale.total) for sale in month_sales), Decimal("0.00"))
    month_cash = sum((cash_service._cash_portion(sale) for sale in month_sales), Decimal("0.00"))
    month_cost = _month_cost(db, [sale.id for sale in month_sales]) if include_costs else None
    month_profit = (
        month_total - month_cost if month_cost is not None else None
    )
    cancelled_month = sum(
        1
        for sale in cancelled
        if _sale_date(sale, timezone_name) >= month_start
    )

    trend_map: dict[date, dict] = {}
    for sale in completed:
        day = _sale_date(sale, timezone_name)
        if day < trend_start:
            continue
        entry = trend_map.setdefault(day, {"count": 0, "total": Decimal("0.00")})
        entry["count"] += 1
        entry["total"] += _decimal(sale.total)
    trend = []
    for offset in range(days):
        day = trend_start + timedelta(days=offset)
        entry = trend_map.get(day, {"count": 0, "total": Decimal("0.00")})
        trend.append(
            {
                "date": day.isoformat(),
                "label": f"{day.day}/{day.month}",
                "count": entry["count"],
                "total": float(entry["total"]),
            }
        )

    payment_map: dict[str, dict] = {}
    for sale in month_sales:
        entry = payment_map.setdefault(
            sale.payment_method, {"count": 0, "total": Decimal("0.00")}
        )
        entry["count"] += 1
        entry["total"] += cash_service._sale_received(sale)
    trade_ins = [
        _decimal(sale.trade_in_total) for sale in month_sales if _decimal(sale.trade_in_total)
    ]
    if trade_ins:
        payment_map["retoma"] = {"count": len(trade_ins), "total": sum(trade_ins)}
    deposits = [
        _decimal(sale.deposit_total) for sale in month_sales if _decimal(sale.deposit_total)
    ]
    if deposits:
        payment_map["abono"] = {"count": len(deposits), "total": sum(deposits)}
    payment_methods = [
        {
            "method": method,
            "label": PAYMENT_LABELS.get(method, method),
            "count": entry["count"],
            "total": float(entry["total"]),
        }
        for method, entry in sorted(
            payment_map.items(),
            key=lambda item: (item[0] not in ("retoma", "abono"), item[1]["total"]),
            reverse=True,
        )
    ]

    device_rows = db.execute(
        select(Device.status, func.count(Device.id)).where(
            Device.deleted_at.is_(None),
            *( [Device.store_id == scope_store] if scope_store is not None else [] ),
        ).group_by(Device.status)
    ).all()
    devices_by_status = {status: int(count) for status, count in device_rows}
    devices_total = sum(devices_by_status.values())

    stock_filters = [
        StockLevel.quantity > 0,
        CatalogProduct.deleted_at.is_(None),
    ]
    if scope_store is not None:
        stock_filters.append(StockLevel.store_id == scope_store)
    products_units = int(
        db.execute(
            select(func.coalesce(func.sum(StockLevel.quantity), 0))
            .select_from(StockLevel)
            .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
            .where(*stock_filters)
        ).scalar_one()
        or 0
    )
    low_filters = [
        StockLevel.min_quantity > 0,
        StockLevel.quantity <= StockLevel.min_quantity,
        CatalogProduct.deleted_at.is_(None),
    ]
    if scope_store is not None:
        low_filters.append(StockLevel.store_id == scope_store)
    low_stock = int(
        db.execute(
            select(func.count(StockLevel.id))
            .select_from(StockLevel)
            .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
            .where(*low_filters)
        ).scalar_one()
        or 0
    )

    inventory_cost = None
    inventory_value = None
    if include_costs:
        device_value = db.execute(
            select(
                func.coalesce(func.sum(Device.purchase_price), 0),
                func.coalesce(func.sum(Device.sale_price), 0),
            ).where(
                Device.deleted_at.is_(None),
                Device.status.in_(("en_stock", "apartado")),
                *( [Device.store_id == scope_store] if scope_store is not None else [] ),
            )
        ).one()
        stock_value = db.execute(
            select(
                func.coalesce(func.sum(StockLevel.quantity * CatalogProduct.cost), 0),
                func.coalesce(
                    func.sum(StockLevel.quantity * CatalogProduct.suggested_price), 0
                ),
            )
            .select_from(StockLevel)
            .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
            .where(*stock_filters)
        ).one()
        inventory_cost = float(_decimal(device_value[0]) + _decimal(stock_value[0]))
        inventory_value = float(_decimal(device_value[1]) + _decimal(stock_value[1]))

    maintenance_filters = [MaintenanceOrder.status == "en_servicio"]
    if scope_store is not None:
        maintenance_filters.append(MaintenanceOrder.store_id == scope_store)
    maintenance_active = int(
        db.execute(
            select(func.count(MaintenanceOrder.id)).where(*maintenance_filters)
        ).scalar_one()
        or 0
    )
    overdue_maintenance = int(
        db.execute(
            select(func.count(MaintenanceOrder.id)).where(
                *maintenance_filters,
                MaintenanceOrder.due_at < _now(),
                (MaintenanceOrder.postponed_until.is_(None))
                | (MaintenanceOrder.postponed_until <= _now()),
            )
        ).scalar_one()
        or 0
    )

    loan_filters = [Loan.status.in_(("pendiente_recepcion", "abierto"))]
    if scope_store is not None:
        loan_filters.append(
            (Loan.origin_store_id == scope_store)
            | (Loan.destination_store_id == scope_store)
        )
    loans_active = int(
        db.execute(select(func.count(Loan.id)).where(*loan_filters)).scalar_one() or 0
    )
    loan_cutoff = _now() - timedelta(days=Config.LOAN_ALERT_DAYS)
    now = _now()
    loans_overdue = int(
        db.execute(
            select(func.count(Loan.id)).where(
                *loan_filters,
                or_(
                    (Loan.loan_type == "persona")
                    & Loan.due_date.is_not(None)
                    & (Loan.due_date <= now),
                    (Loan.loan_type != "persona") & (Loan.loan_date <= loan_cutoff),
                ),
            )
        ).scalar_one()
        or 0
    )

    alerts = alert_service.get_summary(db, actor, store_id=scope_store)

    cash = None
    if scope_store is not None and has_permission(actor, "cash"):
        snapshot = cash_service.get_current(
            db, actor, scope_store, business_date=today.isoformat()
        )
        status = "sin_apertura"
        if snapshot["is_open"]:
            status = "abierta"
        elif snapshot["closing"] is not None:
            status = "cerrada"
        cash = {
            "is_open": snapshot["is_open"],
            "status": status,
            "opening_amount": snapshot["totals"]["opening"],
            "expected_cash": snapshot["totals"]["expected_cash"],
            "difference": snapshot["totals"]["difference"],
        }

    month_ids = [sale.id for sale in month_sales]
    top_map: dict[str, dict] = {}
    if month_ids:
        for item in db.scalars(
            select(SaleItem).where(SaleItem.sale_id.in_(month_ids))
        ).all():
            key = item.description or "Sin descripción"
            entry = top_map.setdefault(
                key, {"description": key, "quantity": 0, "total": Decimal("0.00")}
            )
            entry["quantity"] += int(item.quantity or 0)
            entry["total"] += _decimal(item.line_total)
    top_products = [
        {
            "description": entry["description"],
            "quantity": entry["quantity"],
            "total": float(entry["total"]),
        }
        for entry in sorted(
            top_map.values(), key=lambda item: item["total"], reverse=True
        )[:5]
    ]

    recent_filters = [Sale.deleted_at.is_(None), Sale.status == "completada"]
    if scope_store is not None:
        recent_filters.append(Sale.store_id == scope_store)
    recent_sales = []
    for sale in db.scalars(
        select(Sale)
        .where(*recent_filters)
        .order_by(Sale.created_at.desc(), Sale.id.desc())
        .limit(5)
    ).all():
        sale_store = db.get(Store, sale.store_id)
        user = db.get(User, sale.user_id)
        recent_sales.append(
            {
                "id": sale.id,
                "receipt_number": sale.receipt_number,
                "total": float(sale.total or 0),
                "payment_method": sale.payment_method,
                "created_at": sale.created_at.isoformat() if sale.created_at else None,
                "user_name": user.full_name if user else None,
                "store_name": sale_store.name if sale_store else None,
            }
        )

    low_stock_rows = db.execute(
        select(StockLevel, CatalogProduct, Store)
        .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
        .join(Store, Store.id == StockLevel.store_id)
        .where(*low_filters)
        .order_by((StockLevel.quantity - StockLevel.min_quantity), CatalogProduct.name)
        .limit(8)
    ).all()
    low_stock_list = [
        {
            "store_name": store_row.name,
            "product_name": product.name,
            "sku": product.sku,
            "quantity": int(level.quantity or 0),
            "min_quantity": int(level.min_quantity or 0),
        }
        for level, product, store_row in low_stock_rows
    ]

    if actor.role == "vendedor":
        today_recent = []
        for sale in sorted(today_sales, key=lambda s: s.created_at or _now(), reverse=True)[:15]:
            today_recent.append(
                {
                    "id": sale.id,
                    "receipt_number": sale.receipt_number,
                    "total": float(sale.total or 0),
                    "payment_method": sale.payment_method,
                    "created_at": sale.created_at.isoformat() if sale.created_at else None,
                    "user_name": actor.full_name,
                    "store_name": store.name if store else None,
                }
            )
        return {
            "generated_at": _now().isoformat(),
            "business_date": today.isoformat(),
            "days": 1,
            "store": serialize_store(store) if store else None,
            "scope_label": store.name if store else "Mi tienda",
            "sales": {
                "today_count": len(today_sales),
                "today_total": float(today_total),
                "today_cash": float(today_cash),
                "month_count": 0,
                "month_total": 0.0,
                "month_cash": 0.0,
                "average_ticket": float(today_total / len(today_sales)) if today_sales else 0.0,
                "cancelled_month": 0,
                "cost": None,
                "profit": None,
            },
            "trend": [],
            "payment_methods": [],
            "inventory": {
                "devices_total": 0,
                "devices_in_stock": 0,
                "devices_in_service": 0,
                "devices_loaned": 0,
                "devices_sold": 0,
                "products_units": 0,
                "low_stock": 0,
                "cost": None,
                "value": None,
            },
            "maintenance": {
                "active": 0,
                "overdue": 0,
            },
            "loans": {
                "active": 0,
                "overdue": 0,
                "alert_days": Config.LOAN_ALERT_DAYS,
            },
            "alerts": {
                "total": alerts["total"],
                "maintenance": alerts["maintenance"],
                "loans": alerts["loans"],
            },
            "cash": None,
            "top_products": [],
            "recent_sales": today_recent,
            "low_stock": [],
        }

    return {
        "generated_at": _now().isoformat(),
        "business_date": today.isoformat(),
        "days": days,
        "store": serialize_store(store) if store else None,
        "scope_label": store.name if store else "Todas las tiendas",
        "sales": {
            "today_count": len(today_sales),
            "today_total": float(today_total),
            "today_cash": float(today_cash),
            "month_count": len(month_sales),
            "month_total": float(month_total),
            "month_cash": float(month_cash),
            "average_ticket": float(month_total / len(month_sales)) if month_sales else 0,
            "cancelled_month": cancelled_month,
            "cost": float(month_cost) if month_cost is not None else None,
            "profit": float(month_profit) if month_profit is not None else None,
        },
        "trend": trend,
        "payment_methods": payment_methods,
        "inventory": {
            "devices_total": devices_total,
            "devices_in_stock": devices_by_status.get("en_stock", 0),
            "devices_in_service": devices_by_status.get("en_servicio", 0),
            "devices_loaned": devices_by_status.get("prestado", 0),
            "devices_sold": devices_by_status.get("vendido", 0),
            "products_units": products_units,
            "low_stock": low_stock,
            "cost": inventory_cost,
            "value": inventory_value,
        },
        "maintenance": {
            "active": maintenance_active,
            "overdue": overdue_maintenance,
        },
        "loans": {
            "active": loans_active,
            "overdue": loans_overdue,
            "alert_days": Config.LOAN_ALERT_DAYS,
        },
        "alerts": {
            "total": alerts["total"],
            "maintenance": alerts["maintenance"],
            "loans": alerts["loans"],
        },
        "cash": cash,
        "top_products": top_products,
        "recent_sales": recent_sales,
        "low_stock": low_stock_list,
    }
