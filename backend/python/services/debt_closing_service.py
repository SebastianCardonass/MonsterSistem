"""Cuadre aparte de los equipos vendidos con deuda pendiente.

Los equipos con deuda no entran al cuadre de caja del día, al plante ni al
reporte de ventas cobrados: se administran en su propia pestaña, donde se define
la deuda, se registra el costo, se abona y se cuadra el acumulado.

El cuadre es **acumulado hasta la fecha elegida**: un equipo vendido con deuda
sin definir sigue apareciendo aquí los días que falten hasta que se defina y se
pague, y el total pendiente baja solo cuando se registra el abono.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import Date, func, select
from sqlalchemy.orm import Session

from config import Config
from models import Debt, DebtClosing, DebtPayment, Device, Person, Sale, SaleItem, Store, User
from services.device_identity import serial_label
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.validations import optional_text

STATE_LABELS = {
    "sin_deuda": "Deuda por definir",
    "pendiente": "Deuda definida por pagar",
    "pagada": "Pagada",
}


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _store_timezone(store: Store) -> str:
    return store.timezone or Config.STORE_TIMEZONE


def _resolve_date(db: Session, store: Store, raw: Any) -> date:
    if raw in (None, ""):
        return db.execute(
            select(func.timezone(_store_timezone(store), func.now()).cast(Date))
        ).scalar_one()
    return _parse_date(raw, "La fecha de cierre no es válida.")


def _resolve_from_date(store: Store, raw: Any) -> Optional[date]:
    """Inicio opcional de la ventana; sin él el acumulado arrastra de atrás."""
    if raw in (None, ""):
        return None
    return _parse_date(raw, "La fecha inicial del acumulado no es válida.")


def _parse_date(raw: Any, message: str) -> date:
    try:
        return date.fromisoformat(str(raw))
    except ValueError as exc:
        raise ApiError(message, 400, {"business_date": "Usa el formato AAAA-MM-DD."}) from exc


def _local_day(store: Store, moment: Optional[datetime]) -> Optional[date]:
    if moment is None:
        return None
    aware = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    return aware.astimezone(ZoneInfo(_store_timezone(store))).date()


def _single_store(scope_store: Optional[int]) -> int:
    if scope_store is None:
        raise ApiError(
            "Selecciona una tienda para cerrar los equipos con deuda.",
            422,
            {"store_id": "El cierre es por tienda."},
        )
    return int(scope_store)


def _debt_of(db: Session, device_id: int) -> Optional[Debt]:
    return db.scalars(
        select(Debt).where(
            Debt.device_id == device_id,
            Debt.deleted_at.is_(None),
        )
    ).first()


def _item_row(
    db: Session, store: Store, through: date, item: SaleItem, sale: Sale, device: Optional[Device]
) -> dict:
    person = db.get(Person, sale.person_id) if sale.person_id else None
    debt = _debt_of(db, int(device.id)) if device is not None else None
    if debt is None:
        state = "sin_deuda"
    elif _money(debt.balance) > 0:
        state = "pendiente"
    else:
        state = "pagada"
    sold_on = _local_day(store, sale.created_at)
    return {
        "sale_item_id": int(item.id),
        "sale_id": int(sale.id),
        "receipt_number": sale.receipt_number,
        "talonario_number": sale.talonario_number,
        "sold_at": sale.created_at.isoformat() if sale.created_at else None,
        "sold_date": sold_on.isoformat() if sold_on else None,
        "days_open": max(0, (through - sold_on).days) if sold_on else 0,
        "customer": {
            "name": f"{person.first_name} {person.last_name}".strip() if person else None,
            "phone": person.phone if person else None,
            "document_number": person.document_number if person else None,
        },
        "device": None
        if device is None
        else {
            "id": int(device.id),
            "imei": device.imei,
            "serial_label": serial_label(device.imei),
            "brand": device.brand,
            "model": device.model,
            "title": f"{device.brand} {device.model}".strip(),
            "purchase_price": float(_money(device.purchase_price)),
            "sale_price": float(_money(device.sale_price)),
            "status": device.status,
        },
        "description": item.description,
        "pending_value": float(_money(item.line_total)),
        "state": state,
        "state_label": STATE_LABELS[state],
        "debt": None
        if debt is None
        else {
            "id": int(debt.id),
            "creditor_name": debt.creditor_name,
            "total_amount": float(_money(debt.total_amount)),
            "paid_amount": float(_money(debt.paid_amount)),
            "balance": float(_money(debt.balance)),
            "due_date": debt.due_date.isoformat() if debt.due_date else None,
        },
    }


def _load_day(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    business_date: Optional[str] = None,
    from_date: Optional[str] = None,
) -> tuple[Store, int, date, list[dict], Optional[date]]:
    """Equipos con deuda acumulados hasta `business_date` (inclusive)."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    store_id = _single_store(scope_store)
    store = db.get(Store, store_id)
    if store is None:
        raise ApiError("La tienda no existe.", 404)
    day = _resolve_date(db, store, business_date)
    start = _resolve_from_date(store, from_date)
    timezone_name = _store_timezone(store)

    conditions = [
        Sale.store_id == store_id,
        Sale.status == "completada",
        Sale.deleted_at.is_(None),
        SaleItem.debt_pending.is_(True),
        func.timezone(timezone_name, Sale.created_at).cast(Date) <= day,
    ]
    if start is not None:
        conditions.append(func.timezone(timezone_name, Sale.created_at).cast(Date) >= start)

    rows = db.execute(
        select(SaleItem, Sale, Device)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .outerjoin(Device, Device.id == SaleItem.device_id)
        .where(*conditions)
        .order_by(Sale.created_at.asc(), SaleItem.id.asc())
    ).all()
    return store, store_id, day, [
        _item_row(db, store, day, item, sale, device) for item, sale, device in rows
    ], start


def list_day_items(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    business_date: Optional[str] = None,
) -> list[dict]:
    """Equipos vendidos con deuda pendiente acumulados hasta la fecha."""
    return _load_day(
        db, actor, store_id=store_id, business_date=business_date
    )[3]


def _payments_through(
    db: Session,
    store_id: int,
    day: date,
    timezone_name: str,
    device_ids: list[int],
    start: Optional[date] = None,
) -> Decimal:
    """Abonos registrados a las deudas de esos equipos, acumulados hasta el día."""
    if not device_ids:
        return Decimal("0.00")
    local_day = func.timezone(timezone_name, DebtPayment.created_at).cast(Date)
    conditions = [
        DebtPayment.store_id == store_id,
        DebtPayment.debt_id.in_(
            select(Debt.id).where(
                Debt.deleted_at.is_(None),
                Debt.device_id.in_(device_ids),
            )
        ),
        local_day <= day,
    ]
    if start is not None:
        conditions.append(local_day >= start)
    return _money(
        db.execute(
            select(func.coalesce(func.sum(DebtPayment.amount), 0)).where(*conditions)
        ).scalar_one()
    )


def serialize_closing(db: Session, row: Optional[DebtClosing]) -> Optional[dict]:
    if row is None:
        return None
    user = db.get(User, row.user_id) if row.user_id else None
    store = db.get(Store, row.store_id) if row.store_id else None
    return {
        "id": int(row.id),
        "store_id": int(row.store_id),
        "store_name": store.name if store else None,
        "business_date": row.business_date.isoformat() if row.business_date else None,
        "total_amount": float(_money(row.total_amount)),
        "paid_amount": float(_money(row.paid_amount)),
        "pending_amount": float(_money(row.pending_amount)),
        "notes": row.notes,
        "status": row.status,
        "closed_at": row.closed_at.isoformat() if row.closed_at else None,
        "closed_by": user.full_name if user else None,
    }


def get_closing(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    business_date: Optional[str] = None,
    from_date: Optional[str] = None,
) -> dict:
    """Cuadre acumulado de los equipos con deuda, con su cierre guardado."""
    store, store_id, day, items, start = _load_day(
        db, actor, store_id=store_id, business_date=business_date, from_date=from_date
    )
    device_ids = [int(item["device"]["id"]) for item in items if item["device"]]
    total = sum(
        (Decimal(str(item["pending_value"])) for item in items), Decimal("0.00")
    )
    paid = _payments_through(
        db, store_id, day, _store_timezone(store), device_ids, start
    )
    pending = max(Decimal("0.00"), total - paid)
    supplier_balance = sum(
        (Decimal(str(item["debt"]["balance"])) for item in items if item["debt"]),
        Decimal("0.00"),
    )

    row = db.scalars(
        select(DebtClosing).where(
            DebtClosing.store_id == store_id,
            DebtClosing.business_date == day,
        )
    ).first()

    return {
        "store_id": store_id,
        "store_name": store.name,
        "business_date": day.isoformat(),
        "from_date": start.isoformat() if start else None,
        "accumulated": True,
        "first_sold_date": items[0]["sold_date"] if items else None,
        "items": items,
        "devices_with_debt": sum(1 for item in items if item["state"] != "sin_deuda"),
        "devices_without_debt": sum(1 for item in items if item["state"] == "sin_deuda"),
        "counts": {
            "sin_deuda": sum(1 for item in items if item["state"] == "sin_deuda"),
            "pendiente": sum(1 for item in items if item["state"] == "pendiente"),
            "pagada": sum(1 for item in items if item["state"] == "pagada"),
        },
        "calculated": {
            "total_amount": float(total),
            "paid_amount": float(paid),
            "pending_amount": float(pending),
            "supplier_balance": float(supplier_balance),
        },
        "closing": serialize_closing(db, row),
    }


def close_day(db: Session, actor: User, data: dict[str, Any]) -> dict:
    """Guarda (o actualiza) el cuadre acumulado de los equipos con deuda."""
    scope_store = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    store_id = _single_store(scope_store)
    store = db.get(Store, store_id)
    if store is None:
        raise ApiError("La tienda no existe.", 404)
    day = _resolve_date(db, store, data.get("business_date"))
    from_date = _resolve_from_date(store, data.get("from_date"))
    notes = optional_text(data, "notes", "Las notas", 1000)
    status = (
        validate_status(data.get("status"))
        if data.get("status") not in (None, "")
        else "cuadrada"
    )

    summary = get_closing(
        db,
        actor,
        store_id=store_id,
        business_date=day.isoformat(),
        from_date=from_date.isoformat() if from_date else None,
    )
    calculated = summary["calculated"]

    row = db.scalars(
        select(DebtClosing).where(
            DebtClosing.store_id == store_id,
            DebtClosing.business_date == day,
        )
    ).first()
    if row is None:
        row = DebtClosing(
            store_id=store_id,
            user_id=actor.id,
            business_date=day,
            closed_at=_now(),
        )
        db.add(row)
    row.user_id = actor.id
    row.total_amount = Decimal(str(calculated["total_amount"]))
    row.paid_amount = Decimal(str(calculated["paid_amount"]))
    row.pending_amount = Decimal(str(calculated["pending_amount"]))
    row.notes = notes
    row.status = status
    row.closed_at = _now()
    db.flush()

    log_audit(
        db,
        user=actor,
        action="close_debt_day",
        entity_type="debt_closing",
        entity_id=row.id,
        store_id=store_id,
        details={
            "business_date": day.isoformat(),
            "from_date": summary["from_date"],
            "total_amount": str(row.total_amount),
            "paid_amount": str(row.paid_amount),
            "pending_amount": str(row.pending_amount),
            "status": status,
            "items": len(summary["items"]),
        },
    )
    return {
        "closing": serialize_closing(db, row),
        "items": summary["items"],
        "calculated": calculated,
        "accumulated": True,
        "from_date": summary["from_date"],
    }


def list_closings(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    limit: int = 120,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(DebtClosing)
    if scope_store is not None:
        stmt = stmt.where(DebtClosing.store_id == scope_store)
    rows = db.scalars(
        stmt.order_by(DebtClosing.business_date.desc(), DebtClosing.id.desc())
    ).all()
    return [serialize_closing(db, row) for row in rows[: max(1, min(limit, 500))]]


def validate_status(raw: Any) -> str:
    value = str(raw)
    if value not in ("abierta", "cuadrada"):
        raise ApiError(
            "El estado del cierre no es válido.",
            422,
            {"status": "Usa 'abierta' o 'cuadrada'."},
        )
    return value
