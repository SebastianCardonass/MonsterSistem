"""Serializadores JSON estables para el frontend."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import Config
from models import (
    CashClosing,
    CashMovement,
    CashOpening,
    Category,
    CatalogProduct,
    Debt,
    DebtPayment,
    Device,
    DeviceEvent,
    Loan,
    LoanItem,
    MaintenanceOrder,
    Person,
    Purchase,
    PurchaseItem,
    RepairType,
    Sale,
    SaleItem,
    StockLevel,
    StockMovement,
    Store,
    Technician,
    User,
    UserDevice,
    WarrantyClaim,
)
from utils.permissions import can_delete_devices
from utils.store_access import extra_store_ids

def iso(value: Optional[datetime | date]) -> Optional[str]:
    if value is None:
        return None
    return value.isoformat()


def money(value: Any) -> Optional[float]:
    if value is None:
        return None
    return float(value)


def serialize_store(store: Store) -> dict:
    return {
        "id": store.id,
        "name": store.name,
        "code": store.code,
        "address": store.address,
        "phone": store.phone,
        "email": store.email,
        "timezone": store.timezone,
        "is_active": store.is_active,
        "inventory_without_expense": bool(store.inventory_without_expense),
        "created_at": iso(store.created_at),
        "updated_at": iso(store.updated_at),
    }


def serialize_user(db: Session, user: User) -> dict:
    store = db.get(Store, user.store_id) if user.store_id else None
    extras = [db.get(Store, store_id) for store_id in extra_store_ids(db, user)]
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "phone": user.phone,
        "is_active": user.is_active,
        "can_personal_expenses": bool(user.can_personal_expenses),
        "can_delete_devices": can_delete_devices(user),
        "store_id": user.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "store_timezone": store.timezone if store else None,
        "extra_stores": [
            {"id": extra.id, "name": extra.name}
            for extra in sorted(extras, key=lambda item: item.name)
            if extra.deleted_at is None
        ],
        "last_login_at": iso(user.last_login_at),
        "created_at": iso(user.created_at),
        "updated_at": iso(user.updated_at),
    }


def serialize_category(
    category: Category,
    *,
    product_count: Optional[int] = None,
    device_count: Optional[int] = None,
) -> dict:
    return {
        "id": category.id,
        "name": category.name,
        "description": category.description,
        "control_type": category.control_type,
        "allows_used": category.allows_used,
        "has_battery": category.has_battery,
        "has_memory": category.has_memory,
        "is_active": category.is_active,
        "product_count": product_count,
        "device_count": device_count,
        "created_at": iso(category.created_at),
        "updated_at": iso(category.updated_at),
    }


def serialize_product(
    product: CatalogProduct,
    *,
    category: Optional[Category] = None,
    stock_total: Optional[int] = None,
    stock: Optional[dict] = None,
    low_stock: Optional[bool] = None,
) -> dict:
    return {
        "id": product.id,
        "category_id": product.category_id,
        "category_name": category.name if category else None,
        "name": product.name,
        "brand": product.brand,
        "sku": product.sku,
        "barcode": product.barcode,
        "suggested_price": money(product.suggested_price),
        "cost": money(product.cost),
        "attributes": product.attributes or {},
        "is_active": product.is_active,
        "stock_total": stock_total,
        "stock": stock,
        "low_stock": low_stock,
        "created_at": iso(product.created_at),
        "updated_at": iso(product.updated_at),
    }


def serialize_stock_level(
    level: StockLevel,
    product: CatalogProduct,
    category: Category,
    store: Store,
) -> dict:
    low = bool(level.quantity <= level.min_quantity and level.min_quantity > 0)
    return {
        "id": level.id,
        "store_id": level.store_id,
        "store_name": store.name,
        "store_code": store.code,
        "catalog_product_id": product.id,
        "product_name": product.name,
        "brand": product.brand,
        "sku": product.sku,
        "barcode": product.barcode,
        "category_id": category.id,
        "category_name": category.name,
        "quantity": level.quantity,
        "min_quantity": level.min_quantity,
        "low_stock": low,
        "out_of_stock": level.quantity <= 0,
        "cost": money(product.cost),
        "suggested_price": money(product.suggested_price),
        "is_active": product.is_active,
        "updated_at": iso(level.updated_at),
    }


def serialize_stock_movement(
    movement: StockMovement,
    product: CatalogProduct,
    store: Store,
    user: Optional[User],
) -> dict:
    return {
        "id": movement.id,
        "store_id": movement.store_id,
        "store_name": store.name,
        "catalog_product_id": movement.catalog_product_id,
        "product_name": product.name,
        "sku": product.sku,
        "movement_type": movement.movement_type,
        "quantity": movement.quantity,
        "unit_cost": money(movement.unit_cost),
        "reason": movement.reason,
        "reference_type": movement.reference_type,
        "reference_id": movement.reference_id,
        "user_id": movement.user_id,
        "user_name": user.full_name if user else None,
        "created_at": iso(movement.created_at),
    }


def serialize_device_event(event: DeviceEvent) -> dict:
    return {
        "id": event.id,
        "event_type": event.event_type,
        "description": event.description,
        "person_id": event.person_id,
        "purchase_id": event.purchase_id,
        "sale_id": event.sale_id,
        "maintenance_order_id": event.maintenance_order_id,
        "loan_id": event.loan_id,
        "metadata": event.event_metadata or {},
        "created_at": iso(event.created_at),
    }


def serialize_device(
    db: Session, device: Device, *, include_events: bool = False,
    related: Optional[tuple[Optional[Category], Optional[Store], Optional[RepairType]]] = None,
) -> dict:
    rt_id = getattr(device, "repair_type_id", None)
    if related is None:
        category = db.get(Category, device.category_id)
        store = db.get(Store, device.store_id)
        repair_type = db.get(RepairType, rt_id) if rt_id else None
    else:
        category, store, repair_type = related
    payload = {
        "id": device.id,
        "imei": device.imei,
        "category_id": device.category_id,
        "category_name": category.name if category else None,
        "brand": device.brand,
        "model": device.model,
        "color": device.color,
        "memory_gb": device.memory_gb,
        "battery_percent": device.battery_percent,
        "condition": device.condition,
        "observations": device.observations,
        "purchase_price": money(device.purchase_price),
        "sale_price": money(device.sale_price),
        "store_id": device.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "status": device.status,
        "repair_pending": bool(device.repair_pending),
        "repair_type_id": rt_id,
        "repair_type_name": repair_type.name if repair_type else None,
        "sim_type": device.sim_type,
        "warnings": list(device.warnings or []),
        "debt_pending": bool(device.debt_pending),
        "skip_expense": bool(device.skip_expense),
        "cost_pending": bool(device.cost_pending),
        "supplier_id": getattr(device, "supplier_id", None),
        "supplier_name": getattr(device, "supplier_name", None),
        "sku": device.sku,
        "barcode": device.barcode,
        "serial_number": device.serial_number,
        "processor": device.processor,
        "ram_gb": device.ram_gb,
        "storage_gb": device.storage_gb,
        "screen_inches": float(device.screen_inches) if device.screen_inches is not None else None,
        "created_by": device.created_by,
        "created_at": iso(device.created_at),
        "updated_at": iso(device.updated_at),
    }
    if include_events:
        events = db.scalars(
            select(DeviceEvent)
            .where(DeviceEvent.device_id == device.id)
            .order_by(DeviceEvent.created_at.desc(), DeviceEvent.id.desc())
            .limit(100)
        ).all()
        payload["events"] = [serialize_device_event(event) for event in events]
    return payload


def serialize_person(person: Person) -> dict:
    return {
        "id": person.id,
        "store_id": person.store_id,
        "document_type": person.document_type,
        "document_number": person.document_number,
        "first_name": person.first_name,
        "last_name": person.last_name,
        "full_name": f"{person.first_name} {person.last_name}".strip(),
        "email": person.email,
        "phone": person.phone,
        "address": person.address,
        "notes": person.notes,
        "is_supplier": getattr(person, "is_supplier", False),
        "is_customer": getattr(person, "is_customer", True),
        "created_at": iso(person.created_at),
        "updated_at": iso(person.updated_at),
    }


def serialize_purchase(db: Session, purchase: Purchase, *, include_items: bool = True) -> dict:
    store = db.get(Store, purchase.store_id)
    person = db.get(Person, purchase.person_id) if purchase.person_id else None
    user = db.get(User, purchase.user_id) if purchase.user_id else None
    debts = db.scalars(
        select(Debt).where(
            Debt.purchase_id == purchase.id,
            Debt.deleted_at.is_(None),
        )
    ).all()
    debt_total = sum(
        (Decimal(str(debt.total_amount or 0)) for debt in debts),
        Decimal("0.00"),
    )
    payload = {
        "id": purchase.id,
        "store_id": purchase.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "purchase_type": purchase.purchase_type,
        "person_id": purchase.person_id,
        "person": serialize_person(person) if person else None,
        "user_id": purchase.user_id,
        "user_name": user.full_name if user else None,
        "total": money(purchase.total),
        "payment_method": purchase.payment_method,
        "notes": purchase.notes,
        "debt_total": float(debt_total),
        "debt_count": len(debts),
        "created_at": iso(purchase.created_at),
        "updated_at": iso(purchase.updated_at),
    }
    if include_items:
        items = db.scalars(
            select(PurchaseItem)
            .where(PurchaseItem.purchase_id == purchase.id)
            .order_by(PurchaseItem.id)
        ).all()
        serialized_items = []
        for item in items:
            device = db.get(Device, item.device_id) if item.device_id else None
            serialized_items.append(
                {
                    "id": item.id,
                    "device_id": item.device_id,
                    "catalog_product_id": item.catalog_product_id,
                    "description": item.description,
                    "quantity": item.quantity,
                    "unit_cost": money(item.unit_cost),
                    "subtotal": money(item.subtotal),
                    "device": serialize_device(db, device) if device else None,
                }
            )
        payload["items"] = serialized_items
        payload["device_count"] = sum(1 for item in serialized_items if item["device_id"])
        payload["label_device_ids"] = [item["device_id"] for item in serialized_items if item["device_id"]]
    return payload


def _product_summary(product: Optional[CatalogProduct]) -> Optional[dict]:
    if product is None:
        return None
    return {
        "id": product.id,
        "category_id": product.category_id,
        "name": product.name,
        "brand": product.brand,
        "title": f"{product.brand or ''} {product.name}".strip(),
        "sku": product.sku,
        "barcode": product.barcode,
        "suggested_price": money(product.suggested_price),
        "cost": money(product.cost),
    }


def serialize_debt_payment(db: Session, payment: DebtPayment) -> dict:
    user = db.get(User, payment.user_id) if payment.user_id else None
    return {
        "id": payment.id,
        "debt_id": payment.debt_id,
        "store_id": payment.store_id,
        "amount": money(payment.amount),
        "payment_method": payment.payment_method,
        "notes": payment.notes,
        "cash_movement_id": payment.cash_movement_id,
        "user_id": payment.user_id,
        "user_name": user.full_name if user else None,
        "created_at": iso(payment.created_at),
    }


def serialize_debt(
    db: Session,
    debt: Debt,
    *,
    include_payments: bool = False,
    payment_count: Optional[int] = None,
) -> dict:
    store = db.get(Store, debt.store_id)
    device = db.get(Device, debt.device_id) if debt.device_id else None
    product = db.get(CatalogProduct, debt.catalog_product_id) if debt.catalog_product_id else None
    person = db.get(Person, debt.creditor_person_id) if debt.creditor_person_id else None
    creator = db.get(User, debt.created_by) if debt.created_by else None

    total = Decimal(str(debt.total_amount or 0))
    paid = Decimal(str(debt.paid_amount or 0))
    balance = total - paid
    today = date.today()
    overdue = bool(balance > 0 and debt.due_date is not None and debt.due_date < today)

    payload = {
        "id": debt.id,
        "store_id": debt.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "target_type": "device" if device else "product" if product else "other",
        "device_id": debt.device_id,
        "device": _device_summary(device),
        "catalog_product_id": debt.catalog_product_id,
        "product": _product_summary(product),
        "purchase_id": debt.purchase_id,
        "creditor_person_id": debt.creditor_person_id,
        "creditor": serialize_person(person) if person else None,
        "creditor_name": debt.creditor_name,
        "description": debt.description,
        "total_amount": float(total),
        "paid_amount": float(paid),
        "balance": float(balance),
        "status": "pagada" if balance <= 0 else "pendiente",
        "overdue": overdue,
        "due_date": iso(debt.due_date),
        "notes": debt.notes,
        "created_by": debt.created_by,
        "created_by_name": creator.full_name if creator else None,
        "created_at": iso(debt.created_at),
        "updated_at": iso(debt.updated_at),
        "payment_count": payment_count or 0,
    }
    if include_payments:
        payments = db.scalars(
            select(DebtPayment)
            .where(DebtPayment.debt_id == debt.id)
            .order_by(DebtPayment.created_at.asc(), DebtPayment.id.asc())
        ).all()
        payload["payments"] = [serialize_debt_payment(db, payment) for payment in payments]
        payload["payment_count"] = len(payload["payments"])
    return payload


def serialize_warranty_claim(db: Session, claim: WarrantyClaim) -> dict:
    from services.device_identity import serial_label

    store = db.get(Store, claim.store_id)
    device = db.get(Device, claim.device_id)
    replacement = (
        db.get(Device, claim.replacement_device_id) if claim.replacement_device_id else None
    )
    sale = db.get(Sale, claim.sale_id) if claim.sale_id else None
    person = db.get(Person, claim.person_id) if claim.person_id else None
    repair_type = (
        db.get(RepairType, claim.repair_type_id)
        if getattr(claim, "repair_type_id", None)
        else None
    )
    creator = db.get(User, claim.created_by) if claim.created_by else None
    breakdown = {
        key: money(value) for key, value in (claim.payment_breakdown or {}).items()
    }
    return {
        "id": claim.id,
        "store_id": claim.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "claim_number": claim.claim_number,
        "sale_id": claim.sale_id,
        "sale_item_id": claim.sale_item_id,
        "sale_receipt_number": sale.receipt_number if sale else None,
        "sale_date": iso(sale.created_at) if sale else None,
        "is_pre_system": bool(getattr(claim, "is_pre_system", False)),
        "repair_type_id": getattr(claim, "repair_type_id", None),
        "repair_type_name": repair_type.name if repair_type else None,
        "device_id": claim.device_id,
        "device": _device_summary(device),
        "device_serial_label": serial_label(device.imei) if device else None,
        "person_id": claim.person_id,
        "person": serialize_person(person) if person else None,
        "customer_name": claim.customer_name,
        "reported_fault": claim.reported_fault,
        "status": claim.status,
        "outcome": claim.outcome,
        "replacement_device_id": claim.replacement_device_id,
        "replacement": _device_summary(replacement) if replacement else None,
        "credit_value": money(claim.credit_value),
        "exchange_value": money(claim.exchange_value),
        "difference": money(claim.difference),
        "payment_method": claim.payment_method,
        "payment_breakdown": breakdown,
        "cash_movement_id": claim.cash_movement_id,
        "charge_amount": money(claim.charge_amount),
        "charge_reason": claim.charge_reason,
        "charge_payment_method": claim.charge_payment_method,
        "charge_payment_breakdown": claim.charge_payment_breakdown or {},
        "charged_at": iso(claim.charged_at),
        "responsible": claim.responsible,
        "local_cost": money(claim.local_cost),
        "local_cost_source": claim.local_cost_source,
        "warranty_days": claim.warranty_days,
        "warranty_expires_on": iso(claim.warranty_expires_on),
        "notes": claim.notes,
        "received_at": iso(claim.received_at),
        "resolved_at": iso(claim.resolved_at),
        "closed_at": iso(claim.closed_at),
        "created_by": claim.created_by,
        "created_by_name": creator.full_name if creator else None,
        "created_at": iso(claim.created_at),
        "updated_at": iso(claim.updated_at),
        "ticket_path": f"/garantias/{claim.id}/ticket",
    }


def serialize_sale_item(db: Session, item: SaleItem) -> dict:
    from services.device_identity import serial_label

    device = db.get(Device, item.device_id) if item.device_id else None
    product = db.get(CatalogProduct, item.catalog_product_id) if item.catalog_product_id else None
    gift_ded = Decimal(str(getattr(item, "gift_deduction", 0) or 0))
    raw_discount = Decimal(str(item.discount or 0))
    raw_line_total = Decimal(str(item.line_total or 0))
    raw_unit_price = Decimal(str(item.unit_price or 0))

    if bool(item.is_gift):
        cust_unit_price = Decimal("0")
        cust_discount = Decimal("0")
        cust_line_total = Decimal("0")
    else:
        cust_unit_price = raw_unit_price
        cust_discount = max(Decimal("0"), raw_discount - gift_ded)
        cust_line_total = raw_line_total + gift_ded

    return {
        "id": item.id,
        "sale_id": item.sale_id,
        "item_type": "device" if item.device_id else "product",
        "device_id": item.device_id,
        "catalog_product_id": item.catalog_product_id,
        "description": item.description,
        "quantity": item.quantity,
        "unit_price": money(item.unit_price),
        "discount": money(item.discount),
        "line_total": money(item.line_total),
        "is_gift": bool(item.is_gift),
        "gift_value": money(item.gift_value),
        "gift_deduction": money(gift_ded),
        "customer_unit_price": money(cust_unit_price),
        "customer_discount": money(cust_discount),
        "customer_line_total": money(cust_line_total),
        "debt_pending": bool(item.debt_pending),
        "imei": device.imei if device else None,
        "serial_label": serial_label(device.imei) if device else None,
        "device_status": device.status if device else None,
        "sku": product.sku if product else None,
        "barcode": product.barcode if product else None,
    }


def serialize_sale(
    db: Session,
    sale: Sale,
    *,
    include_items: bool = True,
    item_count: Optional[int] = None,
    device_count: Optional[int] = None,
) -> dict:
    store = db.get(Store, sale.store_id)
    person = db.get(Person, sale.person_id) if sale.person_id else None
    user = db.get(User, sale.user_id) if sale.user_id else None
    cancelled_by_user = db.get(User, sale.cancelled_by) if sale.cancelled_by else None
    breakdown = {
        key: money(value) for key, value in (sale.payment_breakdown or {}).items()
    }
    payload = {
        "id": sale.id,
        "store_id": sale.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "user_id": sale.user_id,
        "user_name": user.full_name if user else None,
        "person_id": sale.person_id,
        "person": serialize_person(person) if person else None,
        "receipt_number": sale.receipt_number,
        "sequence_number": sale.sequence_number,
        "subtotal": money(sale.subtotal),
        "discount": money(sale.discount),
        "total": money(sale.total),
        "payment_method": sale.payment_method,
        "payment_breakdown": breakdown,
        "talonario_number": sale.talonario_number,
        "gift_total": money(sale.gift_total),
        "debt_pending_total": money(sale.debt_pending_total),
        "trade_in_total": money(getattr(sale, "trade_in_total", 0) or 0),
        "layaway_id": sale.layaway_id,
        "deposit_total": money(sale.deposit_total),
        "trade_in_purchase_id": getattr(sale, "trade_in_purchase_id", None),
        "status": sale.status,
        "cancellation_reason": sale.cancellation_reason,
        "cancelled_by": sale.cancelled_by,
        "cancelled_by_name": cancelled_by_user.full_name if cancelled_by_user else None,
        "cancelled_at": iso(sale.cancelled_at),
        "notes": sale.notes,
        "created_at": iso(sale.created_at),
        "updated_at": iso(sale.updated_at),
        "receipt_path": f"/ventas/{sale.id}/comprobante",
        "invoice_path": f"/ventas/{sale.id}/factura.pdf",
    }
    trade_in_info = None
    if getattr(sale, "trade_in_purchase_id", None):
        p_item = db.scalars(
            select(PurchaseItem).where(PurchaseItem.purchase_id == sale.trade_in_purchase_id)
        ).first()
        if p_item and p_item.device_id:
            t_dev = db.get(Device, p_item.device_id)
            if t_dev:
                specs = []
                if t_dev.memory_gb:
                    specs.append(f"{t_dev.memory_gb}GB")
                if t_dev.color:
                    specs.append(str(t_dev.color))
                specs_str = f" ({' / '.join(specs)})" if specs else ""
                trade_in_info = {
                    "purchase_id": sale.trade_in_purchase_id,
                    "device_id": t_dev.id,
                    "brand": t_dev.brand,
                    "model": t_dev.model,
                    "imei": t_dev.imei,
                    "color": t_dev.color,
                    "memory_gb": t_dev.memory_gb,
                    "battery_percent": t_dev.battery_percent,
                    "condition": t_dev.condition,
                    "purchase_price": money(t_dev.purchase_price),
                    "summary": f"{t_dev.brand} {t_dev.model}{specs_str} · IMEI {t_dev.imei}",
                }
    payload["trade_in"] = trade_in_info
    if include_items:
        items = db.scalars(
            select(SaleItem).where(SaleItem.sale_id == sale.id).order_by(SaleItem.id)
        ).all()
        serialized_items = [serialize_sale_item(db, item) for item in items]
        payload["items"] = serialized_items
        payload["item_count"] = len(serialized_items)
        payload["device_count"] = sum(1 for item in serialized_items if item["device_id"])
        payload["product_count"] = sum(1 for item in serialized_items if item["catalog_product_id"])
    else:
        payload["item_count"] = item_count or 0
        payload["device_count"] = device_count or 0
        payload["product_count"] = max(0, (item_count or 0) - (device_count or 0))
    return payload


# ---------------------------------------------------------------------------
# Fase 4: técnicos, mantenimientos, préstamos y alertas
# ---------------------------------------------------------------------------
def aware(value: Optional[datetime]) -> Optional[datetime]:
    """Normaliza fechas de PostgreSQL a UTC consciente de zona."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _device_summary(device: Optional[Device]) -> Optional[dict]:
    if device is None:
        return None
    return {
        "id": device.id,
        "imei": device.imei,
        "brand": device.brand,
        "model": device.model,
        "title": f"{device.brand} {device.model}".strip(),
        "color": device.color,
        "memory_gb": device.memory_gb,
        "battery_percent": device.battery_percent,
        "condition": device.condition,
        "status": device.status,
        "repair_pending": bool(device.repair_pending),
        "warnings": list(device.warnings or []),
        "sale_price": money(device.sale_price),
        "purchase_price": money(device.purchase_price),
        "store_id": device.store_id,
        "sku": device.sku,
        "barcode": device.barcode,
        "serial_number": device.serial_number,
        "processor": device.processor,
        "ram_gb": device.ram_gb,
        "storage_gb": device.storage_gb,
        "screen_inches": float(device.screen_inches) if device.screen_inches is not None else None,
    }


def serialize_technician(
    technician: Technician,
    *,
    store: Optional[Store] = None,
    active_orders: Optional[int] = None,
    order_count: Optional[int] = None,
) -> dict:
    return {
        "id": technician.id,
        "store_id": technician.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "name": technician.name,
        "phone": technician.phone,
        "is_active": technician.is_active,
        "active_orders": active_orders,
        "order_count": order_count,
        "created_at": iso(technician.created_at),
        "updated_at": iso(technician.updated_at),
    }


def serialize_repair_type(
    repair_type: RepairType,
    *,
    order_count: Optional[int] = None,
) -> dict:
    return {
        "id": repair_type.id,
        "name": repair_type.name,
        "default_hours": float(repair_type.default_hours or 0),
        "description": repair_type.description,
        "is_active": repair_type.is_active,
        "order_count": order_count,
        "created_at": iso(repair_type.created_at),
        "updated_at": iso(repair_type.updated_at),
    }


def serialize_maintenance_order(
    db: Session,
    order: MaintenanceOrder,
    *,
    include_events: bool = False,
) -> dict:
    device = db.get(Device, order.device_id) if order.device_id else None
    store = db.get(Store, order.store_id)
    technician = db.get(Technician, order.technician_id)
    repair_type = db.get(RepairType, order.repair_type_id)
    creator = db.get(User, order.created_by) if order.created_by else None

    now = datetime.now(timezone.utc)
    due_at = aware(order.due_at)
    postponed_until = aware(order.postponed_until)
    is_active = order.status == "en_servicio"
    overdue = bool(
        is_active
        and due_at is not None
        and due_at < now
        and (postponed_until is None or postponed_until <= now)
    )
    hours_overdue = 0.0
    if overdue and due_at is not None:
        hours_overdue = round(max(0.0, (now - due_at).total_seconds() / 3600.0), 1)

    payload = {
        "id": order.id,
        "device_id": order.device_id,
        "device": _device_summary(device),
        "store_id": order.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "technician_id": order.technician_id,
        "technician_name": technician.name if technician else None,
        "technician_phone": technician.phone if technician else None,
        "repair_type_id": order.repair_type_id,
        "repair_type_name": repair_type.name if repair_type else None,
        "comment": order.comment,
        "estimated_hours": float(order.estimated_hours or 0),
        "sent_at": iso(order.sent_at),
        "due_at": iso(order.due_at),
        "returned_at": iso(order.returned_at),
        "cost": money(order.cost),
        "cost_source": order.cost_source,
        "notes": order.notes,
        "status": order.status,
        "contacted_at": iso(order.contacted_at),
        "contact_note": order.contact_note,
        "postponed_until": iso(order.postponed_until),
        "is_external": bool(order.is_external),
        "customer_name": order.customer_name,
        "customer_phone": order.customer_phone,
        "customer_document": order.customer_document,
        "external_brand": order.external_brand,
        "external_model": order.external_model,
        "external_color": order.external_color,
        "external_serial": order.external_serial,
        "serial_kind": order.serial_kind,
        "customer_charge": money(order.customer_charge),
        "payment_method": order.payment_method,
        "cash_movement_id": order.cash_movement_id,
        "warranty_intake": bool(order.warranty_intake),
        "added_to_inventory": bool(order.added_to_inventory),
        "invoice_path": f"/mantenimientos/{order.id}/factura",
        "created_by": order.created_by,
        "created_by_name": creator.full_name if creator else None,
        "created_at": iso(order.created_at),
        "updated_at": iso(order.updated_at),
        "overdue": overdue,
        "hours_overdue": hours_overdue,
        "can_return": is_active,
        "can_cancel": is_active,
    }
    if include_events:
        events = db.scalars(
            select(DeviceEvent)
            .where(DeviceEvent.maintenance_order_id == order.id)
            .order_by(DeviceEvent.created_at.asc(), DeviceEvent.id.asc())
        ).all()
        payload["events"] = [serialize_device_event(event) for event in events]
    return payload


def serialize_loan_item(
    db: Session, item: LoanItem, *, include_cost: bool = True
) -> dict:
    device = db.get(Device, item.device_id) if item.device_id else None
    product = db.get(CatalogProduct, item.catalog_product_id) if item.catalog_product_id else None
    if device is not None:
        title = f"{device.brand} {device.model}".strip()
    elif product is not None:
        title = f"{product.brand or ''} {product.name}".strip()
    else:
        title = "Ítem eliminado"
    return {
        "id": item.id,
        "loan_id": item.loan_id,
        "item_type": "device" if item.device_id else "product",
        "device_id": item.device_id,
        "catalog_product_id": item.catalog_product_id,
        "title": title,
        "quantity": item.quantity,
        "unit_price": float(item.unit_price or 0),
        "unit_cost": float(item.unit_cost or 0) if include_cost else None,
        "line_total": float((item.unit_price or 0) * (item.quantity or 0)),
        "settlement_status": item.settlement_status,
        "sale_id": item.sale_id,
        "notes": item.notes,
        "imei": device.imei if device else None,
        "device_status": device.status if device else None,
        "device_store_id": device.store_id if device else None,
        "sku": product.sku if product else None,
        "barcode": product.barcode if product else None,
        "product_name": product.name if product else None,
        "device": _device_summary(device),
    }


def serialize_loan(
    db: Session,
    loan: Loan,
    *,
    include_items: bool = True,
    include_events: bool = False,
    item_count: Optional[int] = None,
    device_count: Optional[int] = None,
    include_costs: bool = True,
) -> dict:
    origin = db.get(Store, loan.origin_store_id)
    destination = db.get(Store, loan.destination_store_id) if loan.destination_store_id else None
    person = db.get(Person, loan.person_id) if loan.person_id else None
    requested_by = db.get(User, loan.requested_by) if loan.requested_by else None
    confirmed_by = db.get(User, loan.confirmed_by) if loan.confirmed_by else None

    now = datetime.now(timezone.utc)
    loan_date = aware(loan.loan_date)
    due_date = aware(loan.due_date) if loan.due_date else None
    active = loan.status in ("pendiente_recepcion", "abierto")
    age_seconds = max(0.0, (now - loan_date).total_seconds()) if loan_date else 0.0
    days_open = int(age_seconds // 86400) if active else 0
    if active and loan.loan_type == "persona" and due_date is not None:
        overdue = now >= due_date
    else:
        overdue = bool(active and age_seconds >= Config.LOAN_ALERT_DAYS * 86400)
    sale = db.get(Sale, loan.sale_id) if loan.sale_id else None

    payload = {
        "id": loan.id,
        "loan_type": loan.loan_type,
        "origin_store_id": loan.origin_store_id,
        "origin_store_name": origin.name if origin else None,
        "origin_store_code": origin.code if origin else None,
        "destination_store_id": loan.destination_store_id,
        "destination_store_name": destination.name if destination else None,
        "destination_store_code": destination.code if destination else None,
        "person_id": loan.person_id,
        "person": serialize_person(person) if person else None,
        "status": loan.status,
        "loan_date": iso(loan.loan_date),
        "due_date": iso(loan.due_date),
        "term_days": loan.term_days,
        "total": float(loan.total or 0),
        "paid_at": iso(loan.paid_at),
        "payment_method": loan.payment_method,
        "payment_breakdown": loan.payment_breakdown or {},
        "sale_id": loan.sale_id,
        "sale_receipt_number": sale.receipt_number if sale else None,
        "confirmed_by": loan.confirmed_by,
        "confirmed_by_name": confirmed_by.full_name if confirmed_by else None,
        "confirmed_at": iso(loan.confirmed_at),
        "returned_at": iso(loan.returned_at),
        "requested_by": loan.requested_by,
        "requested_by_name": requested_by.full_name if requested_by else None,
        "notes": loan.notes,
        "days_open": days_open,
        "overdue": overdue,
        "loan_alert_days": Config.LOAN_ALERT_DAYS,
        "created_at": iso(loan.created_at),
        "updated_at": iso(loan.updated_at),
    }
    if include_items:
        items = db.scalars(
            select(LoanItem).where(LoanItem.loan_id == loan.id).order_by(LoanItem.id)
        ).all()
        serialized_items = [
            serialize_loan_item(db, item, include_cost=include_costs) for item in items
        ]
        payload["items"] = serialized_items
        payload["item_count"] = len(serialized_items)
        payload["device_count"] = sum(1 for item in serialized_items if item["device_id"])
        payload["product_count"] = sum(1 for item in serialized_items if item["catalog_product_id"])
    else:
        payload["item_count"] = item_count or 0
        payload["device_count"] = device_count or 0
        payload["product_count"] = max(0, (item_count or 0) - (device_count or 0))

    if include_events:
        events = db.scalars(
            select(DeviceEvent)
            .where(DeviceEvent.loan_id == loan.id)
            .order_by(DeviceEvent.created_at.asc(), DeviceEvent.id.asc())
        ).all()
        payload["events"] = [serialize_device_event(event) for event in events]
    return payload

def serialize_cash_movement(db: Session, movement: CashMovement) -> dict:
    user = db.get(User, movement.user_id) if movement.user_id else None
    store = db.get(Store, movement.store_id) if movement.store_id else None
    return {
        "id": movement.id,
        "store_id": movement.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "user_id": movement.user_id,
        "user_name": user.full_name if user else None,
        "business_date": iso(movement.business_date),
        "movement_type": movement.movement_type,
        "concept": movement.concept,
        "amount": money(movement.amount),
        "payment_method": movement.payment_method,
        "reference_type": movement.reference_type,
        "reference_id": movement.reference_id,
        "created_at": iso(movement.created_at),
    }


def serialize_cash_opening(db: Session, opening: CashOpening) -> dict:
    user = db.get(User, opening.user_id) if opening.user_id else None
    store = db.get(Store, opening.store_id) if opening.store_id else None
    return {
        "id": opening.id,
        "store_id": opening.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "user_id": opening.user_id,
        "user_name": user.full_name if user else None,
        "business_date": iso(opening.business_date),
        "opening_amount": money(opening.opening_amount),
        "notes": opening.notes,
        "opened_at": iso(opening.opened_at),
        "created_at": iso(opening.created_at),
    }


def serialize_cash_closing(db: Session, closing: CashClosing) -> dict:
    user = db.get(User, closing.user_id) if closing.user_id else None
    reopened_by = db.get(User, closing.reopened_by) if closing.reopened_by else None
    store = db.get(Store, closing.store_id) if closing.store_id else None
    return {
        "id": closing.id,
        "store_id": closing.store_id,
        "store_name": store.name if store else None,
        "store_code": store.code if store else None,
        "user_id": closing.user_id,
        "user_name": user.full_name if user else None,
        "business_date": iso(closing.business_date),
        "opening_amount": money(closing.opening_amount),
        "sales_cash": money(closing.sales_cash),
        "sales_transfer": money(closing.sales_transfer),
        "sales_card": money(closing.sales_card),
        "sales_mixed": money(closing.sales_mixed),
        "sales_total": money(closing.sales_total),
        "other_income": money(closing.other_income),
        "expenses": money(closing.expenses),
        "expected_cash": money(closing.expected_cash),
        "counted_cash": money(closing.counted_cash),
        "difference": money(closing.difference),
        "notes": closing.notes,
        "status": closing.status,
        "reopened_by": closing.reopened_by,
        "reopened_by_name": reopened_by.full_name if reopened_by else None,
        "reopened_at": iso(closing.reopened_at),
        "reopen_reason": closing.reopen_reason,
        "closed_at": iso(closing.closed_at),
        "created_at": iso(closing.created_at),
        "updated_at": iso(closing.updated_at),
    }


def serialize_user_device(device: UserDevice) -> dict:
    return {
        "id": device.id,
        "user_id": device.user_id,
        "device_type": device.device_type,
        "display_name": device.display_name,
        "connection_type": device.connection_type,
        "device_key": device.device_key,
        "vendor_id": device.vendor_id,
        "product_id": device.product_id,
        "serial_number": device.serial_number,
        "metadata": device.device_metadata or {},
        "last_connected_at": iso(device.last_connected_at),
        "last_tested_at": iso(device.last_tested_at),
        "created_at": iso(device.created_at),
        "updated_at": iso(device.updated_at),
    }
