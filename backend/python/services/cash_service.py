"""Caja: aperturas, movimientos, cierres y reaperturas."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import Date, func, select
from sqlalchemy.orm import Session

from config import Config
from models import CashClosing, CashMovement, CashOpening, Sale, Store, User
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.query import business_date_filters
from utils.serializers import (
    serialize_cash_closing,
    serialize_cash_movement,
    serialize_cash_opening,
    serialize_store,
)
from utils.validations import optional_text, require_text, to_money, validate_choice

CASH_MOVEMENT_TYPES = ("ingreso", "egreso")
CASH_PAYMENT_METHODS = ("efectivo",)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(db: Session, store: Store) -> date:
    return db.execute(
        select(func.timezone(store.timezone or Config.STORE_TIMEZONE, func.now()).cast(Date))
    ).scalar_one()


def _parse_date(value: Optional[str], field: str, default: Optional[date] = None) -> date:
    if value in (None, ""):
        if default is None:
            raise ApiError(
                f"La fecha {field} es obligatoria.",
                422,
                {field: "Usa el formato AAAA-MM-DD."},
            )
        return default
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ApiError(
            f"La fecha {field} no es válida.",
            400,
            {field: "Usa el formato AAAA-MM-DD."},
        ) from exc


def _sale_payable(sale: Sale) -> Decimal:
    """Total cobrado en caja: excluye ítems con deuda pendiente."""
    return Decimal(str(sale.total or 0)) - Decimal(str(sale.debt_pending_total or 0))


def _sale_received(sale: Sale) -> Decimal:
    """Dinero que entró hoy: sin la retoma ni el abono que ya se recibió al apartar."""
    return (
        _sale_payable(sale)
        - Decimal(str(sale.trade_in_total or 0))
        - Decimal(str(sale.deposit_total or 0))
    )


def _transfer_portion(breakdown: dict) -> Decimal:
    return sum(
        (
            Decimal(str(value or 0))
            for key, value in (breakdown or {}).items()
            if str(key).startswith("transferencia")
        ),
        Decimal("0.00"),
    )


def _cash_portion(sale: Sale) -> Decimal:
    if sale.payment_method == "efectivo":
        return _sale_received(sale)
    if sale.payment_method == "mixto":
        breakdown = sale.payment_breakdown or {}
        return Decimal(str(breakdown.get("efectivo") or 0))
    return Decimal("0.00")


def _method_portion(sale: Sale, method: str) -> Decimal:
    if sale.payment_method == method and method != "mixto":
        return _sale_received(sale)
    if sale.payment_method == "mixto":
        breakdown = sale.payment_breakdown or {}
        if method == "transferencia":
            return _transfer_portion(breakdown)
        return Decimal(str(breakdown.get(method) or 0))
    return Decimal("0.00")


def _sales_summary(db: Session, store: Store, business_date: date) -> dict:
    timezone_name = store.timezone or Config.STORE_TIMEZONE
    sales = db.scalars(
        select(Sale).where(
            Sale.store_id == store.id,
            Sale.status == "completada",
            Sale.deleted_at.is_(None),
            *business_date_filters(Sale.created_at, timezone_name, business_date, business_date),
        )
    ).all()

    total = sum((_sale_payable(sale) for sale in sales), Decimal("0.00"))
    cash = sum((_cash_portion(sale) for sale in sales), Decimal("0.00"))
    transfer = sum((_method_portion(sale, "transferencia") for sale in sales), Decimal("0.00"))
    card = sum((_method_portion(sale, "tarjeta") for sale in sales), Decimal("0.00"))
    mixed = sum(
        (_sale_received(sale) for sale in sales if sale.payment_method == "mixto"),
        Decimal("0.00"),
    )
    trade_in_total = sum(
        (Decimal(str(sale.trade_in_total or 0)) for sale in sales), Decimal("0.00")
    )
    deposit_total = sum(
        (Decimal(str(sale.deposit_total or 0)) for sale in sales), Decimal("0.00")
    )
    gift_total = sum((Decimal(str(sale.gift_total or 0)) for sale in sales), Decimal("0.00"))
    debt_pending_total = sum(
        (Decimal(str(sale.debt_pending_total or 0)) for sale in sales), Decimal("0.00")
    )
    return {
        "count": len(sales),
        "total": total,
        "cash": cash,
        "transfer": transfer,
        "card": card,
        "mixed": mixed,
        "trade_in_total": trade_in_total,
        "deposit_total": deposit_total,
        "gift_total": gift_total,
        "debt_pending_total": debt_pending_total,
    }


def _movement_summary(db: Session, store_id: int, business_date: date) -> dict:
    movements = db.scalars(
        select(CashMovement)
        .where(
            CashMovement.store_id == store_id,
            CashMovement.business_date == business_date,
        )
        .order_by(CashMovement.created_at.desc(), CashMovement.id.desc())
    ).all()

    income = Decimal("0.00")
    expenses = Decimal("0.00")
    for movement in movements:
        if movement.payment_method != "efectivo":
            continue
        amount = Decimal(str(movement.amount or 0))
        if movement.movement_type == "ingreso":
            income += amount
        elif movement.movement_type == "egreso":
            expenses += amount
    return {
        "movements": movements,
        "income": income,
        "expenses": expenses,
    }


def _build_current(db: Session, store: Store, business_date: date) -> dict:
    opening = db.scalars(
        select(CashOpening).where(
            CashOpening.store_id == store.id,
            CashOpening.business_date == business_date,
        )
    ).first()
    closing = db.scalars(
        select(CashClosing).where(
            CashClosing.store_id == store.id,
            CashClosing.business_date == business_date,
        )
    ).first()

    sales = _sales_summary(db, store, business_date)
    movement_data = _movement_summary(db, store.id, business_date)
    income = movement_data["income"]
    expenses = movement_data["expenses"]

    opening_amount = Decimal(str(opening.opening_amount or 0)) if opening else Decimal("0.00")
    expected_live = opening_amount + income - expenses
    is_closed = bool(closing is not None and closing.status == "cerrada")
    is_open = bool(opening is not None and not is_closed)
    expected_cash = Decimal(str(closing.expected_cash or 0)) if is_closed else expected_live
    counted_cash = Decimal(str(closing.counted_cash or 0)) if is_closed else None
    difference = (
        Decimal(str(closing.difference or 0))
        if is_closed and closing.difference is not None
        else None
    )
    other_income = max(Decimal("0.00"), income - sales["cash"])

    return {
        "store": serialize_store(store),
        "business_date": business_date.isoformat(),
        "is_today": business_date == _today(db, store),
        "opening": serialize_cash_opening(db, opening) if opening else None,
        "closing": serialize_cash_closing(db, closing) if closing else None,
        "is_open": is_open,
        "can_open": opening is None,
        "can_close": is_open,
        "can_reopen": is_closed,
        "sales": {
            "count": sales["count"],
            "total": float(sales["total"]),
            "cash": float(sales["cash"]),
            "transfer": float(sales["transfer"]),
            "card": float(sales["card"]),
            "mixed": float(sales["mixed"]),
            "trade_in_total": float(sales["trade_in_total"]),
            "deposit_total": float(sales["deposit_total"]),
            "gift_total": float(sales["gift_total"]),
            "debt_pending_total": float(sales["debt_pending_total"]),
        },
        "movements": [serialize_cash_movement(db, movement) for movement in movement_data["movements"]],
        "totals": {
            "opening": float(opening_amount),
            "income": float(income),
            "expenses": float(expenses),
            "other_income": float(other_income),
            "expected_cash": float(expected_cash),
            "counted_cash": float(counted_cash) if counted_cash is not None else None,
            "difference": float(difference) if difference is not None else None,
        },
        "generated_at": _now().isoformat(),
    }


def get_current(
    db: Session,
    actor: User,
    store_id: Optional[int],
    business_date: Optional[str] = None,
) -> dict:
    resolved_id = resolve_store_for_actor(db, actor, store_id, required=True, active=True)
    store = db.get(Store, resolved_id)
    selected = _parse_date(business_date, "business_date", default=_today(db, store))
    return _build_current(db, store, selected)


def open_cash(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    store = db.get(Store, store_id)
    business_date = _parse_date(
        data.get("business_date"), "business_date", default=_today(db, store)
    )
    if business_date > _today(db, store):
        raise ApiError(
            "No puedes abrir la caja de una fecha futura.",
            422,
            {"business_date": "Selecciona hoy o una fecha anterior."},
        )

    existing = db.scalars(
        select(CashOpening).where(
            CashOpening.store_id == store_id,
            CashOpening.business_date == business_date,
        )
    ).first()
    if existing is not None:
        raise ApiError(
            "La caja de esa fecha ya tiene una apertura registrada.",
            409,
            {"business_date": "Ya existe una apertura."},
        )

    opening_amount = to_money(data.get("opening_amount"), "El monto de apertura")
    notes = optional_text(data, "notes", "Las notas", 500)

    opening = CashOpening(
        store_id=store_id,
        user_id=actor.id,
        business_date=business_date,
        opening_amount=opening_amount,
        notes=notes,
        opened_at=_now(),
    )
    db.add(opening)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="open_cash",
        entity_type="cash_opening",
        entity_id=opening.id,
        store_id=store_id,
        details={
            "business_date": business_date.isoformat(),
            "opening_amount": str(opening_amount),
        },
    )
    return _build_current(db, store, business_date)


def assert_cash_open(db: Session, store: Store) -> date:
    """Exige la caja del día abierta y devuelve su fecha."""
    business_date = _today(db, store)
    opening = db.scalars(
        select(CashOpening).where(
            CashOpening.store_id == store.id,
            CashOpening.business_date == business_date,
        )
    ).first()
    if opening is None:
        raise ApiError(
            "La caja del día no está abierta. Registra primero la apertura.",
            409,
            {"cash": "Abre la caja del día."},
        )
    closing = db.scalars(
        select(CashClosing).where(
            CashClosing.store_id == store.id,
            CashClosing.business_date == business_date,
        )
    ).first()
    if closing is not None and closing.status == "cerrada":
        raise ApiError(
            "La caja del día ya está cerrada. Reábrela antes de registrar movimientos.",
            409,
            {"cash": "La caja está cerrada."},
        )
    return business_date


def add_movements(
    db: Session,
    actor: User,
    store: Store,
    *,
    movement_type: str,
    concept: str,
    method: str,
    breakdown: Optional[dict],
    total: Decimal,
    reference_type: str,
    reference_id: int,
) -> list[CashMovement]:
    """Un movimiento por medio de pago. Solo el efectivo cambia el esperado de caja."""
    business_date = assert_cash_open(db, store)
    parts = (
        [(key, Decimal(str(value or 0))) for key, value in (breakdown or {}).items()]
        if method == "mixto"
        else [(method, total)]
    )
    rows = [
        CashMovement(
            store_id=store.id,
            user_id=actor.id,
            business_date=business_date,
            movement_type=movement_type,
            concept=concept[:200],
            amount=amount,
            payment_method="transferencia" if str(key).startswith("transferencia") else key,
            reference_type=reference_type,
            reference_id=reference_id,
        )
        for key, amount in parts
        if amount > 0
    ]
    db.add_all(rows)
    db.flush()
    return rows


def create_movement(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    store = db.get(Store, store_id)
    business_date = _parse_date(
        data.get("business_date"), "business_date", default=_today(db, store)
    )

    opening = db.scalars(
        select(CashOpening).where(
            CashOpening.store_id == store_id,
            CashOpening.business_date == business_date,
        )
    ).first()
    if opening is None:
        raise ApiError(
            "La caja no está abierta para esa fecha. Registra primero la apertura.",
            409,
        )

    closing = db.scalars(
        select(CashClosing).where(
            CashClosing.store_id == store_id,
            CashClosing.business_date == business_date,
        )
    ).first()
    if closing is not None and closing.status == "cerrada":
        raise ApiError(
            "La caja ya está cerrada. Reábrela antes de registrar movimientos.",
            409,
        )

    movement_type = validate_choice(
        str(data.get("movement_type", "")),
        CASH_MOVEMENT_TYPES,
        "El tipo de movimiento",
        "movement_type",
    )
    concept = require_text(data, "concept", "El concepto", 3, 200)
    amount = to_money(data.get("amount"), "El monto", minimum=0.01)
    payment_method = validate_choice(
        str(data.get("payment_method") or "efectivo"),
        CASH_PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )

    movement = CashMovement(
        store_id=store_id,
        user_id=actor.id,
        business_date=business_date,
        movement_type=movement_type,
        concept=concept,
        amount=amount,
        payment_method=payment_method,
    )
    db.add(movement)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="cash_income" if movement_type == "ingreso" else "cash_expense",
        entity_type="cash_movement",
        entity_id=movement.id,
        store_id=store_id,
        details={
            "business_date": business_date.isoformat(),
            "concept": concept,
            "amount": str(amount),
        },
    )
    return _build_current(db, store, business_date)


def close_cash(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    store = db.get(Store, store_id)
    business_date = _parse_date(
        data.get("business_date"), "business_date", default=_today(db, store)
    )

    opening = db.scalars(
        select(CashOpening).where(
            CashOpening.store_id == store_id,
            CashOpening.business_date == business_date,
        )
    ).first()
    if opening is None:
        raise ApiError(
            "La caja no tiene apertura para esa fecha. Abre la caja antes de cerrarla.",
            409,
        )

    closing = db.scalars(
        select(CashClosing).where(
            CashClosing.store_id == store_id,
            CashClosing.business_date == business_date,
        )
    ).first()
    if closing is not None and closing.status == "cerrada":
        raise ApiError("La caja de esa fecha ya está cerrada.", 409)

    counted_cash = to_money(data.get("counted_cash"), "El efectivo contado")
    notes = optional_text(data, "notes", "Las notas", 500)

    sales = _sales_summary(db, store, business_date)
    movement_data = _movement_summary(db, store_id, business_date)
    income = movement_data["income"]
    expenses = movement_data["expenses"]
    opening_amount = Decimal(str(opening.opening_amount or 0))
    expected_cash = opening_amount + income - expenses
    if expected_cash < 0:
        raise ApiError(
            "El efectivo esperado no puede ser negativo. Revisa los movimientos de caja.",
            422,
            {"expected_cash": "Los egresos superan la apertura y los ingresos."},
        )
    other_income = max(Decimal("0.00"), income - sales["cash"])

    if closing is None:
        closing = CashClosing(store_id=store_id, business_date=business_date)
        db.add(closing)
    closing.user_id = actor.id
    closing.opening_amount = opening_amount
    closing.sales_cash = sales["cash"]
    closing.sales_transfer = sales["transfer"]
    closing.sales_card = sales["card"]
    closing.sales_mixed = sales["mixed"]
    closing.sales_total = sales["total"]
    closing.other_income = other_income
    closing.expenses = expenses
    closing.expected_cash = expected_cash
    closing.counted_cash = counted_cash
    closing.notes = notes
    closing.status = "cerrada"
    closing.closed_at = _now()
    db.flush()
    db.refresh(closing)

    log_audit(
        db,
        user=actor,
        action="close_cash",
        entity_type="cash_closing",
        entity_id=closing.id,
        store_id=store_id,
        details={
            "business_date": business_date.isoformat(),
            "expected_cash": str(expected_cash),
            "counted_cash": str(counted_cash),
            "difference": str(closing.difference or 0),
        },
    )
    return _build_current(db, store, business_date)


def reopen_cash(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    store = db.get(Store, store_id)
    business_date = _parse_date(
        data.get("business_date"), "business_date", default=_today(db, store)
    )

    closing = db.scalars(
        select(CashClosing)
        .where(
            CashClosing.store_id == store_id,
            CashClosing.business_date == business_date,
        )
        .with_for_update()
    ).first()
    if closing is None:
        raise ApiError("La caja de esa fecha no tiene un cierre registrado.", 409)
    if closing.status != "cerrada":
        raise ApiError("La caja ya está reabierta.", 409)

    reason = require_text(data, "reason", "El motivo de la reapertura", 5, 500)
    closing.status = "reabierta"
    closing.reopened_by = actor.id
    closing.reopened_at = _now()
    closing.reopen_reason = reason
    db.flush()

    log_audit(
        db,
        user=actor,
        action="reopen_cash",
        entity_type="cash_closing",
        entity_id=closing.id,
        store_id=store_id,
        details={"business_date": business_date.isoformat(), "reason": reason},
    )
    return _build_current(db, store, business_date)


def list_closings(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 100,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(CashClosing)
    if scope_store is not None:
        stmt = stmt.where(CashClosing.store_id == scope_store)
    start = _parse_date(date_from, "date_from") if date_from else None
    end = _parse_date(date_to, "date_to") if date_to else None
    if start is not None and end is not None and start > end:
        raise ApiError("La fecha inicial no puede ser mayor que la final.", 422)
    if start is not None:
        stmt = stmt.where(CashClosing.business_date >= start)
    if end is not None:
        stmt = stmt.where(CashClosing.business_date <= end)
    closings = db.scalars(
        stmt.order_by(CashClosing.business_date.desc(), CashClosing.id.desc()).limit(
            max(1, min(limit, 500))
        )
    ).all()
    return [serialize_cash_closing(db, closing) for closing in closings]


def list_movements(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 300,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(CashMovement)
    if scope_store is not None:
        stmt = stmt.where(CashMovement.store_id == scope_store)
    start = _parse_date(date_from, "date_from") if date_from else None
    end = _parse_date(date_to, "date_to") if date_to else None
    if start is not None and end is not None and start > end:
        raise ApiError("La fecha inicial no puede ser mayor que la final.", 422)
    if start is not None:
        stmt = stmt.where(CashMovement.business_date >= start)
    if end is not None:
        stmt = stmt.where(CashMovement.business_date <= end)
    movements = db.scalars(
        stmt.order_by(CashMovement.created_at.desc(), CashMovement.id.desc()).limit(
            max(1, min(limit, 500))
        )
    ).all()
    return [serialize_cash_movement(db, movement) for movement in movements]
