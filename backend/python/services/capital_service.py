"""Plante: capital de trabajo de la tienda, separado por tipo de capital.

El plante es la bolsa de dinero con la que trabaja la tienda. Hay dos bolsas
independientes (`equipos` y `accesorios`) y ambas se componen de:

- La base que fija el administrador (reconte del efectivo disponible).
- Los movimientos derivados de la operación (ventas, arreglos, obsequios).
- Los ajustes manuales del administrador (capital_movements).
- Los gastos personales que el usuario marca como "afecta el plante".

Los valores derivados no se guardan: se calculan desde las ventas, órdenes de
mantenimiento y obsequios, de modo que anular una operación corrige el plante
sin necesidad de movimientos inversos.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import Numeric, case, cast, func, select
from sqlalchemy.orm import Session

from models import (
    CapitalMovement,
    CatalogProduct,
    Debt,
    Device,
    MaintenanceOrder,
    PersonalExpense,
    PersonalExpensePayment,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    StockLevel,
    StockMovement,
    Store,
    StoreCapital,
    User,
    WarrantyClaim,
)
from services import cash_service
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.validations import (
    optional_text,
    parse_bool,
    require_text,
    to_money,
    validate_choice,
)

CAPITAL_TYPES = ("equipos", "accesorios")
CAPITAL_TYPE_LABELS = {"equipos": "equipos", "accesorios": "accesorios"}
MOVEMENT_TYPES = ("ingreso", "egreso", "ajuste")
SIGNED_MOVEMENTS = {"ingreso": Decimal("1"), "ajuste": Decimal("1"), "egreso": Decimal("-1")}

# fracción de una venta que entra en efectivo a la caja del día
_PAYABLE = Sale.total - Sale.debt_pending_total
_CASH_SALE = case(
    (Sale.payment_method == "efectivo", _PAYABLE),
    (
        Sale.payment_method == "mixto",
        func.coalesce(cast(Sale.payment_breakdown["efectivo"].astext, Numeric(12, 2)), 0),
    ),
    else_=0,
)
_CASH_RATIO = _CASH_SALE / func.nullif(_PAYABLE, 0)


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _float(value: Decimal) -> float:
    return float(value)


def validate_capital_type(raw: Any, default: str = "equipos") -> str:
    value = default if raw in (None, "") else str(raw)
    return validate_choice(
        value, CAPITAL_TYPES, "El tipo de plante", "capital_type"
    )


# ---------------------------------------------------------------------------
# Base del plante
# ---------------------------------------------------------------------------
def _base_rows(
    db: Session, store_ids: list[int], capital_type: str
) -> dict[int, StoreCapital]:
    if not store_ids:
        return {}
    rows = db.scalars(
        select(StoreCapital).where(
            StoreCapital.deleted_at.is_(None),
            StoreCapital.capital_type == capital_type,
            StoreCapital.store_id.in_(store_ids),
        )
    ).all()
    return {int(row.store_id): row for row in rows}


def get_base(
    db: Session, store_id: int, capital_type: str = "equipos"
) -> Optional[StoreCapital]:
    return db.scalars(
        select(StoreCapital).where(
            StoreCapital.store_id == store_id,
            StoreCapital.capital_type == capital_type,
            StoreCapital.deleted_at.is_(None),
        )
    ).first()


def fix_base(db: Session, actor: User, data: dict[str, Any]) -> dict:
    """Fija (o vuelve a fijar) la base del plante de una tienda y tipo."""
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    capital_type = validate_capital_type(data.get("capital_type"))
    if data.get("base_amount") in (None, ""):
        raise ApiError(
            "Indica el monto del plante.",
            422,
            {"base_amount": "El monto es obligatorio."},
        )
    amount = to_money(data.get("base_amount"), "El monto del plante", minimum=0)
    notes = optional_text(data, "notes", "Las notas", 500)

    row = get_base(db, int(store_id), capital_type)
    previous = _money(row.base_amount) if row is not None else None
    now = datetime.now(timezone.utc)
    if row is None:
        row = StoreCapital(
            store_id=store_id, capital_type=capital_type, created_at=now
        )
        db.add(row)
    row.base_amount = amount
    row.fixed_by = actor.id
    row.fixed_at = now
    row.notes = notes
    db.flush()

    log_audit(
        db,
        user=actor,
        action="fix_capital_base",
        entity_type="store_capital",
        entity_id=row.id,
        store_id=store_id,
        details={
            "capital_type": capital_type,
            "base_amount": str(amount),
            "previous_base_amount": None if previous is None else str(previous),
            "fixed_at": now.isoformat(),
            "notes": notes,
        },
    )
    return {
        "store_id": int(store_id),
        "capital_type": capital_type,
        "base_amount": _float(amount),
        "previous_base_amount": None if previous is None else _float(previous),
        "fixed_at": now.isoformat(),
        "fixed_by": actor.full_name,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Movimientos manuales (efectivo que reporta el administrador)
# ---------------------------------------------------------------------------
def create_movement(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    capital_type = validate_capital_type(data.get("capital_type"))
    movement_type = validate_choice(
        str(data.get("movement_type") or ""),
        MOVEMENT_TYPES,
        "El tipo de movimiento",
        "movement_type",
    )
    amount = to_money(data.get("amount"), "El valor del movimiento", minimum=0)
    if amount <= 0:
        raise ApiError(
            "El valor del movimiento debe ser mayor que cero.",
            422,
            {"amount": "Usa un valor mayor que cero."},
        )
    concept = require_text(data, "concept", "El concepto", max_length=200)

    row = CapitalMovement(
        store_id=store_id,
        capital_type=capital_type,
        movement_type=movement_type,
        concept=concept,
        amount=amount,
        user_id=actor.id,
    )
    db.add(row)
    db.flush()

    log_audit(
        db,
        user=actor,
        action="create_capital_movement",
        entity_type="capital_movement",
        entity_id=row.id,
        store_id=store_id,
        details={
            "capital_type": capital_type,
            "movement_type": movement_type,
            "amount": str(amount),
            "concept": concept,
        },
    )
    return serialize_capital_movement(db, row)


def list_movements(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    capital_type: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(CapitalMovement)
    if scope_store is not None:
        stmt = stmt.where(CapitalMovement.store_id == scope_store)
    if capital_type not in (None, ""):
        stmt = stmt.where(
            CapitalMovement.capital_type
            == validate_capital_type(capital_type)
        )
    rows = db.scalars(
        stmt.order_by(CapitalMovement.created_at.desc(), CapitalMovement.id.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    return [serialize_capital_movement(db, row) for row in rows]


def delete_movement(db: Session, actor: User, movement_id: int) -> dict:
    row = db.get(CapitalMovement, movement_id)
    if row is None:
        raise ApiError("El movimiento no existe.", 404)
    resolve_store_for_actor(db, actor, int(row.store_id), required=True)
    db.delete(row)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="delete_capital_movement",
        entity_type="capital_movement",
        entity_id=movement_id,
        store_id=int(row.store_id),
        details={"amount": str(row.amount), "concept": row.concept},
    )
    return {"id": movement_id, "deleted": True}


def serialize_capital_movement(db: Session, row: CapitalMovement) -> dict:
    user = db.get(User, int(row.user_id)) if row.user_id else None
    store = db.get(Store, int(row.store_id)) if row.store_id else None
    return {
        "id": int(row.id),
        "store_id": int(row.store_id),
        "store_name": store.name if store else None,
        "capital_type": row.capital_type,
        "movement_type": row.movement_type,
        "concept": row.concept,
        "amount": float(row.amount),
        "signed_amount": float(_money(row.amount) * SIGNED_MOVEMENTS[row.movement_type]),
        "reference_type": row.reference_type,
        "reference_id": int(row.reference_id) if row.reference_id else None,
        "user_id": int(row.user_id),
        "user_name": user.full_name if user else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


# ---------------------------------------------------------------------------
# Gastos personales (punto 3 del requerimiento)
# ---------------------------------------------------------------------------
def assert_personal_expenses_allowed(actor: User) -> None:
    if actor.role in ("superadministrador", "administrador") or bool(
        getattr(actor, "can_personal_expenses", False)
    ):
        return
    raise ApiError(
        "Tu usuario no tiene habilitados los gastos personales.",
        403,
        {"user": "Pide al administrador que habilite la opción."},
    )


def _parse_date(value: Any, field: str, default: Optional[date] = None) -> date:
    if value in (None, ""):
        if default is None:
            raise ApiError(
                f"La fecha {field} es obligatoria.", 422, {field: "Usa el formato AAAA-MM-DD."}
            )
        return default
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ApiError(
            f"La fecha {field} no es válida.", 400, {field: "Usa el formato AAAA-MM-DD."}
        ) from exc


def create_personal_expense(db: Session, actor: User, data: dict[str, Any]) -> dict:
    assert_personal_expenses_allowed(actor)
    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id") or actor.store_id, required=True, active=True
    )
    expense_type = validate_choice(
        str(data.get("expense_type") or "gasto"),
        ("gasto", "deuda"),
        "El tipo de registro",
        "expense_type",
    )
    description = require_text(data, "description", "La descripción", max_length=200)
    observation = optional_text(data, "observation", "La observación", 1000)
    amount = to_money(data.get("amount"), "El valor del gasto o deuda", minimum=0)
    if amount <= 0:
        raise ApiError(
            "El valor debe ser mayor que cero.",
            422,
            {"amount": "Usa un valor mayor que cero."},
        )
    capital_type = validate_capital_type(data.get("capital_type"))
    affects = parse_bool(data.get("affects_plante"), True)
    expense_date = _parse_date(data.get("expense_date"), "expense_date", _today())

    creditor_name = None
    due_date = None
    paid_amount = Decimal("0.00")
    status = "pendiente"

    if expense_type == "gasto":
        paid_amount = amount
        status = "pagado"
    else:
        creditor_name = optional_text(data, "creditor_name", "El acreedor", 150)
        due_date_raw = data.get("due_date")
        if due_date_raw:
            due_date = _parse_date(due_date_raw, "due_date")

        initial_raw = data.get("initial_payment")
        if initial_raw not in (None, ""):
            initial_payment = to_money(initial_raw, "El abono inicial", minimum=0)
            if initial_payment > amount:
                raise ApiError(
                    "El abono inicial no puede superar el monto de la deuda.",
                    422,
                    {"initial_payment": "Máximo el total de la deuda."},
                )
            paid_amount = initial_payment
            if paid_amount == amount:
                status = "pagada"
            elif paid_amount > 0:
                status = "parcial"

    row = PersonalExpense(
        store_id=store_id,
        user_id=actor.id,
        description=description,
        observation=observation,
        amount=amount,
        expense_date=expense_date,
        affects_plante=affects,
        capital_type=capital_type,
        expense_type=expense_type,
        creditor_name=creditor_name,
        paid_amount=paid_amount,
        due_date=due_date,
        status=status,
    )
    db.add(row)
    db.flush()

    if expense_type == "deuda" and paid_amount > 0:
        payment = PersonalExpensePayment(
            expense_id=row.id,
            store_id=store_id,
            user_id=actor.id,
            amount=paid_amount,
            payment_method=str(data.get("payment_method") or "efectivo"),
            payment_date=expense_date,
            notes=optional_text(data, "payment_notes", "Las notas del abono", 1000) or "Abono inicial",
        )
        db.add(payment)
        db.flush()

    log_audit(
        db,
        user=actor,
        action="create_personal_expense",
        entity_type="personal_expense",
        entity_id=row.id,
        store_id=store_id,
        details={
            "description": description,
            "amount": str(amount),
            "expense_type": expense_type,
            "affects_plante": affects,
            "capital_type": capital_type,
            "expense_date": expense_date.isoformat(),
        },
    )
    return serialize_personal_expense(db, row)


def create_expense_payment(
    db: Session, actor: User, expense_id: int, data: dict[str, Any]
) -> dict:
    assert_personal_expenses_allowed(actor)
    expense = db.get(PersonalExpense, expense_id)
    if expense is None or expense.deleted_at is not None:
        raise ApiError("El gasto o deuda no existe.", 404)
    if getattr(expense, "expense_type", "gasto") != "deuda":
        raise ApiError("Solo se pueden realizar abonos a deudas.", 422)
    resolve_store_for_actor(db, actor, int(expense.store_id), required=True)

    current_paid = _money(expense.paid_amount)
    total = _money(expense.amount)
    balance = total - current_paid
    if balance <= 0:
        raise ApiError("Esta deuda ya está totalmente pagada.", 409)

    amount = to_money(data.get("amount"), "El valor del abono", minimum=0.01)
    if amount > balance:
        raise ApiError(
            f"El abono no puede superar el saldo pendiente (${balance:,.0f}).".replace(",", "."),
            422,
            {"amount": f"Saldo restante: {balance:.2f}."},
        )

    payment_method = str(data.get("payment_method") or "efectivo")
    payment_date = _parse_date(data.get("payment_date"), "payment_date", _today())
    notes = optional_text(data, "notes", "Las notas del abono", 1000)

    payment = PersonalExpensePayment(
        expense_id=expense.id,
        store_id=expense.store_id,
        user_id=actor.id,
        amount=amount,
        payment_method=payment_method,
        payment_date=payment_date,
        notes=notes,
    )
    db.add(payment)

    new_paid = current_paid + amount
    expense.paid_amount = new_paid
    if new_paid >= total:
        expense.status = "pagada"
    else:
        expense.status = "parcial"
    db.flush()

    log_audit(
        db,
        user=actor,
        action="pay_business_expense_debt",
        entity_type="personal_expense_payment",
        entity_id=payment.id,
        store_id=int(expense.store_id),
        details={
            "expense_id": expense.id,
            "amount": str(amount),
            "new_balance": str(total - new_paid),
        },
    )
    return {
        "payment": serialize_expense_payment(db, payment),
        "expense": serialize_personal_expense(db, expense),
    }


def list_expense_payments(
    db: Session, actor: User, expense_id: int
) -> list[dict]:
    assert_personal_expenses_allowed(actor)
    expense = db.get(PersonalExpense, expense_id)
    if expense is None or expense.deleted_at is not None:
        raise ApiError("El gasto o deuda no existe.", 404)
    resolve_store_for_actor(db, actor, int(expense.store_id), required=True)

    rows = db.scalars(
        select(PersonalExpensePayment)
        .where(PersonalExpensePayment.expense_id == expense_id)
        .order_by(PersonalExpensePayment.payment_date.desc(), PersonalExpensePayment.id.desc())
    ).all()
    return [serialize_expense_payment(db, row) for row in rows]


def delete_expense_payment(
    db: Session, actor: User, expense_id: int, payment_id: int
) -> dict:
    assert_personal_expenses_allowed(actor)
    expense = db.get(PersonalExpense, expense_id)
    if expense is None or expense.deleted_at is not None:
        raise ApiError("La deuda no existe.", 404)
    resolve_store_for_actor(db, actor, int(expense.store_id), required=True)

    payment = db.get(PersonalExpensePayment, payment_id)
    if payment is None or int(payment.expense_id) != int(expense_id):
        raise ApiError("El abono no existe.", 404)

    expense.paid_amount = max(Decimal("0.00"), _money(expense.paid_amount) - _money(payment.amount))
    total = _money(expense.amount)
    if expense.paid_amount >= total:
        expense.status = "pagada"
    elif expense.paid_amount > 0:
        expense.status = "parcial"
    else:
        expense.status = "pendiente"

    db.delete(payment)
    db.flush()

    log_audit(
        db,
        user=actor,
        action="delete_business_expense_payment",
        entity_type="personal_expense_payment",
        entity_id=payment_id,
        store_id=int(expense.store_id),
        details={"amount": str(payment.amount), "expense_id": expense_id},
    )
    return {"id": payment_id, "deleted": True, "expense": serialize_personal_expense(db, expense)}


def serialize_expense_payment(db: Session, payment: PersonalExpensePayment) -> dict:
    user = db.get(User, int(payment.user_id)) if payment.user_id else None
    return {
        "id": int(payment.id),
        "expense_id": int(payment.expense_id),
        "store_id": int(payment.store_id),
        "user_id": int(payment.user_id),
        "user_name": user.full_name if user else None,
        "amount": float(payment.amount),
        "payment_method": payment.payment_method,
        "payment_date": payment.payment_date.isoformat() if payment.payment_date else None,
        "notes": payment.notes,
        "created_at": payment.created_at.isoformat() if payment.created_at else None,
    }


def list_personal_expenses(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    only_own: bool = False,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(PersonalExpense).where(PersonalExpense.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(PersonalExpense.store_id == scope_store)
    if only_own:
        stmt = stmt.where(PersonalExpense.user_id == actor.id)
    rows = db.scalars(
        stmt.order_by(PersonalExpense.expense_date.desc(), PersonalExpense.id.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    return [serialize_personal_expense(db, row) for row in rows]


def delete_personal_expense(db: Session, actor: User, expense_id: int) -> dict:
    row = db.get(PersonalExpense, expense_id)
    if row is None or row.deleted_at is not None:
        raise ApiError("El gasto o deuda no existe.", 404)
    assert_personal_expenses_allowed(actor)
    if actor.role not in ("superadministrador", "administrador") and int(row.user_id) != int(actor.id):
        raise ApiError("Solo puedes eliminar tus propios gastos o deudas.", 403)
    row.deleted_at = datetime.now(timezone.utc)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="delete_personal_expense",
        entity_type="personal_expense",
        entity_id=row.id,
        store_id=int(row.store_id),
        details={"description": row.description, "amount": str(row.amount)},
    )
    return {"id": int(row.id), "deleted": True}


def serialize_personal_expense(db: Session, row: PersonalExpense) -> dict:
    user = db.get(User, int(row.user_id)) if row.user_id else None
    exp_type = getattr(row, "expense_type", "gasto") or "gasto"
    paid = float(row.paid_amount or 0)
    total = float(row.amount or 0)
    balance = max(0.0, total - paid) if exp_type == "deuda" else 0.0
    status = getattr(row, "status", None)
    if not status:
        status = "pagado" if exp_type == "gasto" else ("pagada" if balance == 0 else ("parcial" if paid > 0 else "pendiente"))

    return {
        "id": int(row.id),
        "store_id": int(row.store_id),
        "user_id": int(row.user_id),
        "user_name": user.full_name if user else None,
        "description": row.description,
        "observation": row.observation,
        "amount": total,
        "expense_date": row.expense_date.isoformat() if row.expense_date else None,
        "affects_plante": bool(row.affects_plante),
        "capital_type": row.capital_type,
        "expense_type": exp_type,
        "creditor_name": getattr(row, "creditor_name", None),
        "paid_amount": paid,
        "balance": balance,
        "due_date": row.due_date.isoformat() if getattr(row, "due_date", None) else None,
        "status": status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _today() -> date:
    return datetime.now(timezone.utc).date()


# ---------------------------------------------------------------------------
# Movimientos derivados
# ---------------------------------------------------------------------------
def _sale_lines(
    db: Session,
    store_id: int,
    since: Optional[datetime],
    *,
    value_column,
    predicates: tuple,
) -> tuple[Decimal, Decimal]:
    """(valor total, fracción en efectivo) de las líneas de venta indicadas."""
    stmt = (
        select(
            func.coalesce(func.sum(value_column), 0),
            func.coalesce(func.sum(value_column * _CASH_RATIO), 0),
        )
        .select_from(SaleItem)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(
            Sale.store_id == store_id,
            Sale.status == "completada",
            Sale.deleted_at.is_(None),
            *predicates,
        )
    )
    if since is not None:
        stmt = stmt.where(Sale.created_at >= since)
    total, cash = db.execute(stmt).one()
    return _money(total), _money(cash)


def _equipment_sales(db: Session, store_id: int, since: Optional[datetime]):
    return _sale_lines(
        db,
        store_id,
        since,
        value_column=SaleItem.line_total,
        predicates=(
            SaleItem.device_id.isnot(None),
            SaleItem.is_gift.is_(False),
            SaleItem.debt_pending.is_(False),
        ),
    )


def _accessory_sales(db: Session, store_id: int, since: Optional[datetime]):
    return _sale_lines(
        db,
        store_id,
        since,
        value_column=SaleItem.line_total,
        predicates=(
            SaleItem.catalog_product_id.isnot(None),
            SaleItem.is_gift.is_(False),
        ),
    )


def _gift_lines(db: Session, store_id: int, since: Optional[datetime]):
    return _sale_lines(
        db,
        store_id,
        since,
        value_column=SaleItem.gift_value,
        predicates=(
            SaleItem.catalog_product_id.isnot(None),
            SaleItem.is_gift.is_(True),
        ),
    )


def _gift_units(db: Session, store_id: int, since: Optional[datetime]) -> int:
    conditions = [
        Sale.store_id == store_id,
        Sale.status == "completada",
        Sale.deleted_at.is_(None),
        SaleItem.catalog_product_id.isnot(None),
        SaleItem.is_gift.is_(True),
    ]
    if since is not None:
        conditions.append(Sale.created_at >= since)
    return int(
        db.execute(
            select(func.coalesce(func.sum(SaleItem.quantity), 0))
            .select_from(SaleItem)
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(*conditions)
        ).scalar_one()
    )


def _repairs_charged(db: Session, store_id: int, since: Optional[datetime]) -> tuple[Decimal, Decimal]:
    """Cobros de reparaciones de equipos que no son del inventario."""
    conditions = [
        MaintenanceOrder.store_id == store_id,
        MaintenanceOrder.status == "devuelto",
        MaintenanceOrder.is_external.is_(True),
    ]
    if since is not None:
        conditions.append(MaintenanceOrder.returned_at >= since)
    cash_term = case(
        (MaintenanceOrder.payment_method == "efectivo", MaintenanceOrder.customer_charge),
        else_=0,
    )
    total, cash = db.execute(
        select(
            func.coalesce(func.sum(MaintenanceOrder.customer_charge), 0),
            func.coalesce(func.sum(cash_term), 0),
        ).where(*conditions)
    ).one()
    return _money(total), _money(cash)


def _repair_costs(db: Session, store_id: int, since: Optional[datetime]) -> Decimal:
    """Valor pagado al técnico de las reparaciones ya devueltas."""
    conditions = [
        MaintenanceOrder.store_id == store_id,
        MaintenanceOrder.status == "devuelto",
    ]
    if since is not None:
        conditions.append(MaintenanceOrder.returned_at >= since)
    return _money(
        db.execute(
            select(func.coalesce(func.sum(MaintenanceOrder.cost), 0)).where(*conditions)
        ).scalar_one()
    )


def _manual_totals(
    db: Session, store_id: int, capital_type: str, since: Optional[datetime]
) -> tuple[Decimal, Decimal]:
    conditions = [
        CapitalMovement.store_id == store_id,
        CapitalMovement.capital_type == capital_type,
    ]
    if since is not None:
        conditions.append(CapitalMovement.created_at >= since)
    income = _money(
        db.execute(
            select(func.coalesce(func.sum(CapitalMovement.amount), 0)).where(
                *conditions,
                CapitalMovement.movement_type.in_(("ingreso", "ajuste")),
            )
        ).scalar_one()
    )
    expense = _money(
        db.execute(
            select(func.coalesce(func.sum(CapitalMovement.amount), 0)).where(
                *conditions, CapitalMovement.movement_type == "egreso"
            )
        ).scalar_one()
    )
    return income, expense


def _personal_totals(
    db: Session, store_id: int, capital_type: str, since: Optional[datetime] = None
) -> Decimal:
    # 1. Gastos directos con affects_plante
    gasto_conditions = [
        PersonalExpense.store_id == store_id,
        PersonalExpense.capital_type == capital_type,
        PersonalExpense.affects_plante.is_(True),
        PersonalExpense.deleted_at.is_(None),
        func.coalesce(PersonalExpense.expense_type, "gasto") == "gasto",
    ]
    gastos_sum = db.execute(
        select(func.coalesce(func.sum(PersonalExpense.amount), 0)).where(*gasto_conditions)
    ).scalar_one()

    # 2. Abonos a deudas del negocio con affects_plante
    payment_stmt = (
        select(func.coalesce(func.sum(PersonalExpensePayment.amount), 0))
        .select_from(PersonalExpensePayment)
        .join(PersonalExpense, PersonalExpense.id == PersonalExpensePayment.expense_id)
        .where(
            PersonalExpense.store_id == store_id,
            PersonalExpense.capital_type == capital_type,
            PersonalExpense.affects_plante.is_(True),
            PersonalExpense.deleted_at.is_(None),
            PersonalExpense.expense_type == "deuda",
        )
    )
    payments_sum = db.execute(payment_stmt).scalar_one()

    return _money(gastos_sum) + _money(payments_sum)


def _equipment_stock_cost(db: Session, store_id: int) -> Decimal:
    """Suma automática de costos de compra de equipos en stock que NO tienen deuda."""
    has_active_debt = (
        select(1)
        .where(
            Debt.device_id == Device.id,
            Debt.deleted_at.is_(None),
            Debt.balance > 0,
        )
        .exists()
    )
    stmt = (
        select(func.coalesce(func.sum(Device.purchase_price), 0))
        .where(
            Device.store_id == store_id,
            Device.deleted_at.is_(None),
            Device.status.in_(("en_stock", "apartado")),
            func.coalesce(Device.debt_pending, False).is_(False),
            ~has_active_debt,
        )
    )
    return _money(db.execute(stmt).scalar_one())


def _used_purchases_total(db: Session, store_id: int, since: Optional[datetime] = None) -> Decimal:
    """Total pagado en compras de usados de equipos."""
    stmt = (
        select(func.coalesce(func.sum(Purchase.total), 0))
        .where(
            Purchase.store_id == store_id,
            Purchase.deleted_at.is_(None),
        )
    )
    if since is not None:
        stmt = stmt.where(Purchase.created_at >= since)
    return _money(db.execute(stmt).scalar_one())


def _warranty_maintenance_costs(db: Session, store_id: int, since: Optional[datetime] = None) -> Decimal:
    """Arreglos pagados con el plante.

    Las órdenes con origen "plante" cuentan siempre y las pagadas con la caja del
    día nunca. Las anteriores a esa opción solo cuentan si fueron por garantía.
    """
    has_claim = (
        select(1)
        .where(WarrantyClaim.device_id == MaintenanceOrder.device_id)
        .exists()
    )
    stmt = (
        select(func.coalesce(func.sum(MaintenanceOrder.cost), 0))
        .where(
            MaintenanceOrder.store_id == store_id,
            MaintenanceOrder.status == "devuelto",
            (MaintenanceOrder.cost_source == "plante")
            | (
                MaintenanceOrder.cost_source.is_(None)
                & (MaintenanceOrder.warranty_intake.is_(True) | has_claim)
            ),
        )
    )
    if since is not None:
        stmt = stmt.where(
            func.coalesce(MaintenanceOrder.returned_at, MaintenanceOrder.created_at) >= since
        )
    # Arreglos que el local asumió desde el reclamo, sin orden de mantenimiento.
    claims = select(func.coalesce(func.sum(WarrantyClaim.local_cost), 0)).where(
        WarrantyClaim.store_id == store_id,
        WarrantyClaim.deleted_at.is_(None),
        WarrantyClaim.local_cost_source == "plante",
    )
    if since is not None:
        claims = claims.where(WarrantyClaim.local_cost_at >= since)
    return _money(db.execute(stmt).scalar_one()) + _money(db.execute(claims).scalar_one())


def _direct_device_purchases(db: Session, store_id: int, since: Optional[datetime] = None) -> Decimal:
    """Costos de compra de dispositivos ingresados al inventario.

    No cuenta las compras de usados, el inventario montado sin gasto ni los
    arreglos (repair_cost), que se descuentan aparte según de dónde se pagaron.
    Un equipo borrado deja de contar, salvo que se haya perdido de verdad.
    """
    in_purchase = (
        select(1)
        .where(PurchaseItem.device_id == Device.id)
        .exists()
    )
    stmt = (
        select(func.coalesce(func.sum(func.greatest(Device.purchase_price - Device.repair_cost, 0)), 0))
        .where(
            Device.store_id == store_id,
            Device.deleted_at.is_(None) | Device.delete_keeps_expense.is_(True),
            Device.skip_expense.is_(False),
            ~in_purchase,
        )
    )
    if since is not None:
        stmt = stmt.where(Device.created_at >= since)
    return _money(db.execute(stmt).scalar_one())


def _accessory_stock_cost(db: Session, store_id: int) -> Decimal:
    """Suma automática de costos de compra de accesorios en inventario (stock * costo)."""
    stmt = (
        select(func.coalesce(func.sum(StockLevel.quantity * CatalogProduct.cost), 0))
        .select_from(StockLevel)
        .join(CatalogProduct, CatalogProduct.id == StockLevel.catalog_product_id)
        .where(
            StockLevel.store_id == store_id,
            CatalogProduct.deleted_at.is_(None),
        )
    )
    return _money(db.execute(stmt).scalar_one())


def _accessory_purchases_total(db: Session, store_id: int, since: Optional[datetime] = None) -> Decimal:
    """Costo total de compras de accesorios ingresados al inventario."""
    stmt = (
        select(func.coalesce(func.sum(StockMovement.quantity * CatalogProduct.cost), 0))
        .select_from(StockMovement)
        .join(CatalogProduct, CatalogProduct.id == StockMovement.catalog_product_id)
        .where(
            StockMovement.store_id == store_id,
            StockMovement.movement_type == "entrada",
        )
    )
    if since is not None:
        stmt = stmt.where(StockMovement.created_at >= since)
    return _money(db.execute(stmt).scalar_one())


def _pending_gift_reimbursement(db: Session, store_id: int) -> Decimal:
    """Accesorios regalados en ventas de teléfonos (pendiente por pagar al plante de accesorios)."""
    stmt = (
        select(func.coalesce(func.sum(SaleItem.gift_value), 0))
        .select_from(SaleItem)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(
            Sale.store_id == store_id,
            Sale.status == "completada",
            Sale.deleted_at.is_(None),
            SaleItem.is_gift.is_(True),
        )
    )
    return _money(db.execute(stmt).scalar_one())


def _store_components(
    db: Session, store_id: int, row: Optional[StoreCapital], capital_type: str
) -> dict[str, Decimal]:
    since = row.fixed_at if row is not None else None
    base_capital = _money(row.base_amount) if row is not None else Decimal("0.00")
    equipment_total, equipment_cash = _equipment_sales(db, store_id, since)
    accessory_total, accessory_cash = _accessory_sales(db, store_id, since)
    gift_total, gift_cash = _gift_lines(db, store_id, since)
    repairs_total, repairs_cash = _repairs_charged(db, store_id, since)
    costs = _repair_costs(db, store_id, since)
    income, expense = _manual_totals(db, store_id, capital_type, since)
    personal = _personal_totals(db, store_id, capital_type)

    if capital_type == "equipos":
        inventory_cost = _equipment_stock_cost(db, store_id)
        used_purchases = _used_purchases_total(db, store_id, since)
        warranty_costs = _warranty_maintenance_costs(db, store_id, since)
        direct_devs = _direct_device_purchases(db, store_id, since)
        acc_purchases = Decimal("0.00")
        pending_gift = Decimal("0.00")
        total_deductions = used_purchases + warranty_costs + direct_devs + personal + expense

        # Capital adicional representa el efectivo disponible:
        # Base fijada + Ventas + Ingresos manuales - (Gastos y Deducciones)
        admin_capital = base_capital + equipment_total + income - total_deductions
        total_plante = inventory_cost + admin_capital

        sales_total = equipment_total
        sales_cash = equipment_cash
        gifts = Decimal("0.00")
        discounted = gift_total
    else:
        inventory_cost = _accessory_stock_cost(db, store_id)
        used_purchases = Decimal("0.00")
        warranty_costs = Decimal("0.00")
        direct_devs = Decimal("0.00")
        acc_purchases = _accessory_purchases_total(db, store_id, since)
        pending_gift = _pending_gift_reimbursement(db, store_id)
        gift_earnings = pending_gift
        total_deductions = acc_purchases + personal + expense

        # En accesorios: Base + Ventas + Ganancia obsequios + Ingresos manuales - Deducciones
        admin_capital = base_capital + accessory_total + gift_earnings + income - total_deductions
        total_plante = inventory_cost + admin_capital

        sales_total, sales_cash = accessory_total, accessory_cash
        gifts = gift_total
        discounted = Decimal("0.00")

    return {
        "base": base_capital,
        "base_amount": base_capital,
        "admin_capital": admin_capital,
        "inventory_cost": inventory_cost,
        "total_plante": total_plante,
        "used_purchases": used_purchases,
        "warranty_costs": warranty_costs,
        "direct_device_purchases": direct_devs,
        "accessory_purchases": acc_purchases,
        "pending_gift_reimbursement": pending_gift,
        "gift_earnings": gift_earnings if capital_type == "accesorios" else Decimal("0.00"),
        "total_deductions": total_deductions,
        "net_plante": admin_capital,
        "current": admin_capital,
        "sales_total": sales_total,
        "sales_cash": sales_cash,
        "gifts": gifts,
        "gift_discount": discounted,
        "repairs_total": repairs_total,
        "repairs_cash": repairs_cash,
        "repair_costs": costs,
        "manual_income": income,
        "manual_expense": expense,
        "personal": personal,
        "personal_expenses": personal,
        "cash": admin_capital,
    }


def _store_ids_in_scope(db: Session, scope_store: Optional[int]) -> list[int]:
    if scope_store is not None:
        return [int(scope_store)]
    stores = db.scalars(
        select(Store).where(Store.is_active.is_(True), Store.deleted_at.is_(None))
    ).all()
    return [int(store.id) for store in stores]


def _drawer_by_store(
    db: Session, actor: User, store_ids: list[int]
) -> tuple[dict[int, Decimal], int]:
    """Efectivo esperado de hoy por tienda y cuántas cajas están abiertas."""
    totals: dict[int, Decimal] = {}
    open_stores = 0
    for store_id in store_ids:
        try:
            snapshot = cash_service.get_current(db, actor, store_id)
        except ApiError:
            continue
        totals[store_id] = _money(snapshot["totals"]["expected_cash"])
        if snapshot["is_open"]:
            open_stores += 1
    return totals, open_stores


def position(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    capital_type: Optional[str] = None,
) -> dict:
    """Posición del plante de una tienda (o de todas, para el superadmin)."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    tipo = validate_capital_type(capital_type)
    store_ids = _store_ids_in_scope(db, scope_store)
    capitals = _base_rows(db, store_ids, tipo)
    covered = sorted(capitals)
    missing = [store_id for store_id in store_ids if store_id not in capitals]

    keys = (
        "base",
        "admin_capital",
        "inventory_cost",
        "total_plante",
        "used_purchases",
        "warranty_costs",
        "direct_device_purchases",
        "accessory_purchases",
        "pending_gift_reimbursement",
        "total_deductions",
        "net_plante",
        "sales_total",
        "sales_cash",
        "gifts",
        "gift_discount",
        "repairs_total",
        "repairs_cash",
        "repair_costs",
        "manual_income",
        "manual_expense",
        "personal",
        "current",
        "cash",
    )
    aggregated: dict[str, Decimal] = {key: Decimal("0.00") for key in keys}
    stores_detail: list[dict] = []
    gift_units = 0
    for store_id in store_ids:
        row = capitals.get(store_id)
        components = _store_components(db, store_id, row, tipo)
        for key in keys:
            aggregated[key] += components[key]
        if row is not None:
            gift_units += _gift_units(db, store_id, row.fixed_at)
        store = db.get(Store, store_id)
        stores_detail.append(
            {
                "store_id": store_id,
                "store_name": store.name if store else None,
                "base": _float(components["base"]),
                "current": _float(components["current"]),
                "inventory_cost": _float(components["inventory_cost"]),
                "total_plante": _float(components["total_plante"]),
                "fixed_at": row.fixed_at.isoformat() if row and row.fixed_at else None,
                "fixed_by": _user_name(db, row.fixed_by) if row else None,
            }
        )

    single = capitals[covered[0]] if len(covered) == 1 else None
    drawer_totals, open_stores = _drawer_by_store(db, actor, store_ids)
    drawer = sum(drawer_totals.values(), Decimal("0.00"))

    derived = (
        aggregated["sales_total"]
        + aggregated["repairs_total"]
        + aggregated["gifts"]
        + aggregated["manual_income"]
        - aggregated["repair_costs"]
        - aggregated["manual_expense"]
        - aggregated["personal"]
    )
    current = _float(aggregated["net_plante"]) if covered else None

    return {
        "store_id": scope_store,
        "capital_type": tipo,
        "fixed": bool(covered) and not missing,
        "partial": bool(covered) and bool(missing),
        "stores": len(store_ids),
        "stores_with_plante": len(covered),
        "stores_without_plante": len(missing),
        "base": _float(aggregated["base"]),
        "base_amount": _float(aggregated["base"]),
        "admin_capital": _float(aggregated["admin_capital"]),
        "inventory_cost": _float(aggregated["inventory_cost"]),
        "total_plante": _float(aggregated["total_plante"]),
        "used_purchases": _float(aggregated["used_purchases"]),
        "warranty_costs": _float(aggregated["warranty_costs"]),
        "direct_device_purchases": _float(aggregated["direct_device_purchases"]),
        "accessory_purchases": _float(aggregated["accessory_purchases"]),
        "pending_gift_reimbursement": _float(aggregated["pending_gift_reimbursement"]),
        "total_deductions": _float(aggregated["total_deductions"]),
        "personal_expenses": _float(aggregated["personal"]),
        "net_plante": _float(aggregated["net_plante"]),
        "sales_total": _float(aggregated["sales_total"]),
        "sales_cash": _float(aggregated["sales_cash"]),
        "movements": {
            "sales": _float(aggregated["sales_total"]),
            "sales_cash": _float(aggregated["sales_cash"]),
            "gifts": _float(aggregated["gifts"]),
            "gift_units": gift_units,
            "gift_discount": _float(aggregated["gift_discount"]),
            "repairs_charged": _float(aggregated["repairs_total"]),
            "repairs_charged_cash": _float(aggregated["repairs_cash"]),
            "repair_costs": _float(aggregated["repair_costs"]),
            "manual_income": _float(aggregated["manual_income"]),
            "manual_expense": _float(aggregated["manual_expense"]),
            "personal": _float(aggregated["personal"]),
        },
        "current": _float(current) if current is not None else None,
        "cash": _float(aggregated["net_plante"]),
        "drawer_cash": _float(drawer),
        "drawer_open_stores": open_stores,
        "suggested_base": _float(drawer - derived),
        "fixed_at": single.fixed_at.isoformat() if single and single.fixed_at else None,
        "fixed_by": _user_name(db, single.fixed_by) if single else None,
        "notes": single.notes if single else None,
        "stores_detail": stores_detail,
    }


def _user_name(db: Session, user_id: Optional[int]) -> Optional[str]:
    if user_id is None:
        return None
    user = db.get(User, int(user_id))
    return user.full_name if user else None
