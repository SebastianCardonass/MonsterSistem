"""Deudas por objeto de inventario y abonos individuales."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import Date, and_, case, func, or_, select
from sqlalchemy.orm import Session

from models import (
    CashMovement,
    CatalogProduct,
    Debt,
    DebtPayment,
    Device,
    DeviceEvent,
    Person,
    Store,
    User,
)
from services import purchase_service
from services.catalog_service import get_product
from services.device_identity import serial_label
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import serialize_debt
from utils.validations import (
    PAYMENT_METHODS,
    optional_text,
    parse_optional_int,
    require_text,
    to_money,
    validate_choice,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _business_date(db: Session, store: Store) -> date:
    return db.execute(
        select(func.timezone(store.timezone, func.now()).cast(Date))
    ).scalar_one()


def _parse_date(value: Any, field: str = "due_date") -> Optional[date]:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ApiError(
            "La fecha límite no es válida.",
            422,
            {field: "Usa el formato AAAA-MM-DD."},
        ) from exc


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _assert_access(actor: User, debt: Debt) -> None:
    if debt.deleted_at is not None:
        raise ApiError("La deuda no existe.", 404)
    if actor.role != "superadministrador" and int(debt.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a esta deuda.", 403)


def _creditor_fields(
    db: Session, data: dict[str, Any], store_id: int
) -> tuple[Optional[int], str]:
    person_id = parse_optional_int(
        data.get("creditor_person_id"), "creditor_person_id", 1
    )
    if person_id:
        person = purchase_service.person_in_store(db, person_id, int(store_id))
        return person.id, f"{person.first_name} {person.last_name}".strip()

    name = optional_text(data, "creditor_name", "El acreedor", 150)
    if not name:
        raise ApiError(
            "Indica quién es el acreedor de la deuda.",
            422,
            {"creditor_name": "El acreedor es obligatorio."},
        )
    return None, name


def _target_fields(
    db: Session,
    actor: User,
    data: dict[str, Any],
) -> tuple[int, Optional[Device], Optional[CatalogProduct], str]:
    device_id = parse_optional_int(data.get("device_id"), "device_id", 1)
    product_id = parse_optional_int(
        data.get("catalog_product_id"), "catalog_product_id", 1
    )
    if device_id and product_id:
        raise ApiError(
            "Una deuda se vincula a un dispositivo o a un producto, no a ambos.",
            422,
            {"device_id": "Selecciona solo un objeto."},
        )

    device: Optional[Device] = None
    product: Optional[CatalogProduct] = None
    description: Optional[str] = None

    if device_id:
        device = db.get(Device, device_id)
        if device is None or device.deleted_at is not None:
            raise ApiError("El dispositivo no existe.", 404)
        if actor.role != "superadministrador" and int(device.store_id) != int(
            actor.store_id or 0
        ):
            raise ApiError("No tienes acceso a este dispositivo.", 403)
        store_id = int(device.store_id)
        description = (
            f"{device.brand} {device.model} · {serial_label(device.imei)} {device.imei}"
        )
    elif product_id:
        product = get_product(db, product_id)
        store_id = int(
            resolve_store_for_actor(
                db,
                actor,
                data.get("store_id"),
                required=True,
                active=True,
            )
        )
        description = product.name
        if product.sku:
            description = f"{product.name} · {product.sku}"
    else:
        store_id = int(
            resolve_store_for_actor(
                db,
                actor,
                data.get("store_id"),
                required=True,
                active=True,
            )
        )

    custom = optional_text(data, "description", "La descripción", 200)
    if custom:
        description = custom
    if not description:
        raise ApiError(
            "Describe el objeto al que pertenece la deuda.",
            422,
            {"description": "La descripción es obligatoria."},
        )
    return store_id, device, product, description


def _device_event(
    db: Session,
    *,
    debt: Debt,
    actor: User,
    description: str,
    metadata: dict,
) -> None:
    if not debt.device_id:
        return
    db.add(
        DeviceEvent(
            device_id=debt.device_id,
            store_id=debt.store_id,
            user_id=actor.id,
            person_id=debt.creditor_person_id,
            event_type="otro",
            description=description,
            event_metadata=metadata,
        )
    )


def _add_payment(
    db: Session,
    actor: User,
    debt: Debt,
    *,
    amount: Decimal,
    payment_method: str,
    notes: Optional[str],
) -> DebtPayment:
    balance = _money(debt.total_amount) - _money(debt.paid_amount)
    if amount <= 0:
        raise ApiError(
            "El abono debe ser mayor que cero.",
            422,
            {"amount": "Monto inválido."},
        )
    if amount > balance:
        raise ApiError(
            "El abono supera el saldo pendiente de la deuda.",
            422,
            {"amount": f"Saldo disponible: {balance:.2f}."},
        )

    payment = DebtPayment(
        debt_id=debt.id,
        store_id=debt.store_id,
        amount=amount,
        payment_method=payment_method,
        notes=notes,
        user_id=actor.id,
    )
    db.add(payment)
    db.flush()

    debt.paid_amount = _money(debt.paid_amount) + amount

    if payment_method == "efectivo":
        store = db.get(Store, debt.store_id)
        movement = CashMovement(
            store_id=debt.store_id,
            user_id=actor.id,
            business_date=_business_date(db, store),
            movement_type="egreso",
            concept=f"Abono deuda #{debt.id} · {debt.description}",
            amount=amount,
            payment_method="efectivo",
            reference_type="debt_payment",
            reference_id=payment.id,
        )
        db.add(movement)
        db.flush()
        payment.cash_movement_id = movement.id

    _device_event(
        db,
        debt=debt,
        actor=actor,
        description=(
            f"Abono a deuda #{debt.id}: ${amount:,.0f} "
            f"({payment_method}) · {debt.creditor_name}"
        ).replace(",", "."),
        metadata={
            "debt_id": debt.id,
            "payment_id": payment.id,
            "amount": str(amount),
            "payment_method": payment_method,
        },
    )
    log_audit(
        db,
        user=actor,
        action="pay_debt",
        entity_type="debt",
        entity_id=debt.id,
        store_id=debt.store_id,
        details={
            "amount": str(amount),
            "payment_method": payment_method,
            "payment_id": payment.id,
        },
    )
    return payment


def _serialize_pending_device(db: Session, device: Device) -> dict:
    store = db.get(Store, device.store_id)
    return {
        "id": device.id,
        "imei": device.imei,
        "serial_label": serial_label(device.imei),
        "brand": device.brand,
        "model": device.model,
        "title": f"{device.brand} {device.model}".strip(),
        "color": device.color,
        "memory_gb": device.memory_gb,
        "purchase_price": float(device.purchase_price or 0),
        "sale_price": float(device.sale_price or 0),
        "store_id": device.store_id,
        "store_name": store.name if store else None,
        "created_at": device.created_at.isoformat() if device.created_at else None,
        "supplier_id": getattr(device, "supplier_id", None),
        "supplier_name": getattr(device, "supplier_name", None),
    }


def list_pending_devices(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
) -> list[dict]:
    """Equipos ingresados con 'deuda pendiente' que aún no tienen Debt creada."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Device).where(
        Device.debt_pending.is_(True),
        Device.deleted_at.is_(None),
    )
    if scope_store is not None:
        stmt = stmt.where(Device.store_id == scope_store)
    if supplier_id is not None:
        stmt = stmt.where(Device.supplier_id == supplier_id)
    devices = db.scalars(
        stmt.order_by(Device.created_at.asc(), Device.id.asc()).limit(500)
    ).all()
    return [_serialize_pending_device(db, device) for device in devices]


def define_device_debt(
    db: Session,
    actor: User,
    device_id: int,
    data: dict[str, Any],
) -> dict:
    """Resuelve la deuda pendiente de un equipo: fija su costo de compra y
    crea la Debt con el monto indicado; limpia la marca debt_pending."""
    device = db.get(Device, device_id)
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(
        actor.store_id or 0
    ):
        raise ApiError("No tienes acceso a este dispositivo.", 403)
    if not device.debt_pending:
        raise ApiError(
            "Este dispositivo no tiene una deuda pendiente por definir.",
            409,
        )

    purchase_price = to_money(
        data.get("purchase_price"),
        "El costo de compra",
        minimum=0.01,
    )
    debt_amount = to_money(
        data.get("debt_amount"),
        "El monto de la deuda",
        minimum=0.01,
    )
    if debt_amount > purchase_price:
        raise ApiError(
            "La deuda no puede superar el costo del equipo.",
            422,
            {"debt_amount": "Máximo: " + f"{purchase_price:,.0f}".replace(",", ".") + "."},
        )
    creditor_person_id, creditor_name = _creditor_fields(db, data, device.store_id)
    due_date = _parse_date(data.get("due_date"))
    notes = optional_text(data, "notes", "Las notas", 2000)

    device.purchase_price = purchase_price
    device.repair_cost = 0
    device.debt_pending = False
    if creditor_person_id:
        device.supplier_id = creditor_person_id
    if creditor_name:
        device.supplier_name = creditor_name

    debt = Debt(
        store_id=int(device.store_id),
        device_id=device.id,
        creditor_person_id=creditor_person_id,
        creditor_name=creditor_name,
        description=(
            f"{device.brand} {device.model} · {serial_label(device.imei)} {device.imei}"
        ),
        total_amount=debt_amount,
        due_date=due_date,
        notes=notes,
        created_by=actor.id,
    )
    db.add(debt)
    db.flush()

    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=device.store_id,
            user_id=actor.id,
            person_id=creditor_person_id,
            event_type="otro",
            description=(
                f"Deuda pendiente definida: {debt.description} · {creditor_name} "
                f"· ${_money(debt.total_amount):,.0f} (costo ${purchase_price:,.0f})"
            ).replace(",", "."),
            event_metadata={
                "debt_id": debt.id,
                "total_amount": str(debt.total_amount),
                "purchase_price": str(purchase_price),
                "creditor_name": creditor_name,
            },
        )
    )
    log_audit(
        db,
        user=actor,
        action="define_device_debt",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={
            "debt_id": debt.id,
            "purchase_price": str(purchase_price),
            "debt_amount": str(debt_amount),
            "creditor_name": creditor_name,
        },
    )
    db.flush()
    return serialize_debt(db, debt, include_payments=True)


def list_debts(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    creditor_person_id: Optional[int] = None,
    creditor_name: Optional[str] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Debt).where(Debt.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(Debt.store_id == scope_store)
    if creditor_person_id is not None:
        stmt = stmt.where(Debt.creditor_person_id == creditor_person_id)
    elif creditor_name is not None:
        stmt = stmt.where(Debt.creditor_name == creditor_name)

    today = date.today()
    if status == "pendiente":
        stmt = stmt.where(Debt.balance > 0)
    elif status == "pagada":
        stmt = stmt.where(Debt.balance <= 0)
    elif status == "vencida":
        stmt = stmt.where(
            Debt.balance > 0,
            Debt.due_date.is_not(None),
            Debt.due_date < today,
        )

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
        device_match = select(Device.id).where(
            or_(
                Device.imei.like(f"%{value}%"),
                func.lower(Device.brand).like(like),
                func.lower(Device.model).like(like),
            )
        )
        product_match = select(CatalogProduct.id).where(
            or_(
                func.lower(CatalogProduct.name).like(like),
                func.lower(func.coalesce(CatalogProduct.brand, "")).like(like),
                func.lower(CatalogProduct.sku).like(like),
                func.lower(CatalogProduct.barcode).like(like),
            )
        )
        stmt = stmt.where(
            or_(
                func.lower(Debt.creditor_name).like(like),
                func.lower(Debt.description).like(like),
                Debt.creditor_person_id.in_(person_match),
                Debt.device_id.in_(device_match),
                Debt.catalog_product_id.in_(product_match),
            )
        )

    debts = list(
        db.scalars(
            stmt.order_by(
                case((Debt.balance > 0, 0), else_=1),
                Debt.due_date.asc().nulls_last(),
                Debt.created_at.desc(),
                Debt.id.desc(),
            ).limit(max(1, min(limit, 500)))
        )
    )

    counts: dict[int, int] = {}
    if debts:
        rows = db.execute(
            select(DebtPayment.debt_id, func.count(DebtPayment.id))
            .where(DebtPayment.debt_id.in_([debt.id for debt in debts]))
            .group_by(DebtPayment.debt_id)
        ).all()
        counts = {int(debt_id): int(count) for debt_id, count in rows}

    return [
        serialize_debt(
            db,
            debt,
            payment_count=counts.get(int(debt.id), 0),
        )
        for debt in debts
    ]


def get_summary(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    today = date.today()
    stmt = select(
        func.count(Debt.id),
        func.coalesce(func.sum(Debt.total_amount), 0),
        func.coalesce(func.sum(Debt.paid_amount), 0),
        func.coalesce(func.sum(Debt.balance), 0),
        func.coalesce(func.sum(case((Debt.balance > 0, 1), else_=0)), 0),
        func.coalesce(func.sum(case((Debt.balance <= 0, 1), else_=0)), 0),
        func.coalesce(
            func.sum(
                case(
                    (
                        and_(
                            Debt.balance > 0,
                            Debt.due_date.is_not(None),
                            Debt.due_date < today,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
    ).where(Debt.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(Debt.store_id == scope_store)

    (
        total_count,
        total_amount,
        paid_amount,
        balance,
        active_count,
        paid_count,
        overdue_count,
    ) = db.execute(stmt).one()

    return {
        "store_id": scope_store,
        "debt_count": int(total_count or 0),
        "active_count": int(active_count or 0),
        "paid_count": int(paid_count or 0),
        "overdue_count": int(overdue_count or 0),
        "total_amount": float(total_amount or 0),
        "paid_amount": float(paid_amount or 0),
        "balance": float(balance or 0),
    }


def get_debts_by_supplier(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    include_all_people: bool = False,
) -> list[dict]:
    """Resumen agrupado por proveedor/acreedor: cuánto se debe a cada uno."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    today = date.today()

    stmt = (
        select(
            Debt.creditor_person_id,
            Debt.creditor_name,
            func.count(Debt.id).label("debt_count"),
            func.coalesce(func.sum(case((Debt.balance > 0, 1), else_=0)), 0).label("active_count"),
            func.coalesce(func.sum(case((Debt.balance <= 0, 1), else_=0)), 0).label("paid_count"),
            func.coalesce(func.sum(Debt.total_amount), 0).label("total_amount"),
            func.coalesce(func.sum(Debt.paid_amount), 0).label("paid_amount"),
            func.coalesce(func.sum(Debt.balance), 0).label("balance"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                Debt.balance > 0,
                                Debt.due_date.is_not(None),
                                Debt.due_date < today,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("overdue_count"),
        )
        .where(Debt.deleted_at.is_(None))
    )
    if scope_store is not None:
        stmt = stmt.where(Debt.store_id == scope_store)

    stmt = stmt.group_by(Debt.creditor_person_id, Debt.creditor_name).order_by(
        func.sum(Debt.balance).desc(),
        Debt.creditor_name.asc(),
    )

    rows = db.execute(stmt).all()
    debt_by_person: dict[int, dict] = {}
    unlinked_debts: list[dict] = []

    for r in rows:
        row_dict = {
            "creditor_person_id": r.creditor_person_id,
            "creditor_name": r.creditor_name,
            "debt_count": int(r.debt_count or 0),
            "active_count": int(r.active_count or 0),
            "paid_count": int(r.paid_count or 0),
            "total_amount": float(r.total_amount or 0),
            "paid_amount": float(r.paid_amount or 0),
            "balance": float(r.balance or 0),
            "overdue_count": int(r.overdue_count or 0),
        }
        if r.creditor_person_id:
            debt_by_person[r.creditor_person_id] = row_dict
        else:
            row_dict["document_type"] = None
            row_dict["document_number"] = None
            row_dict["phone"] = None
            row_dict["email"] = None
            row_dict["address"] = None
            row_dict["notes"] = None
            unlinked_debts.append(row_dict)

    person_ids = list(debt_by_person.keys())
    if include_all_people:
        cond = Person.is_supplier.is_(True)
        if scope_store is not None:
            cond = and_(cond, purchase_service.visible_in_store(scope_store))
        if person_ids:
            cond = or_(cond, Person.id.in_(person_ids))
        all_people = list(
            db.scalars(
                select(Person)
                .where(Person.deleted_at.is_(None), cond)
                .order_by(Person.first_name, Person.last_name)
            ).all()
        )
    else:
        all_people = list(
            db.scalars(
                select(Person)
                .where(Person.deleted_at.is_(None), Person.id.in_(person_ids))
            ).all()
        ) if person_ids else []

    people_results = []
    for person in all_people:
        stats = debt_by_person.get(person.id, {
            "creditor_person_id": person.id,
            "creditor_name": f"{person.first_name} {person.last_name}".strip(),
            "debt_count": 0,
            "active_count": 0,
            "paid_count": 0,
            "total_amount": 0.0,
            "paid_amount": 0.0,
            "balance": 0.0,
            "overdue_count": 0,
        })
        people_results.append({
            "creditor_person_id": person.id,
            "creditor_name": f"{person.first_name} {person.last_name}".strip(),
            "document_type": person.document_type,
            "document_number": person.document_number,
            "phone": person.phone,
            "email": person.email,
            "address": person.address,
            "notes": person.notes,
            "debt_count": stats["debt_count"],
            "active_count": stats["active_count"],
            "paid_count": stats["paid_count"],
            "total_amount": stats["total_amount"],
            "paid_amount": stats["paid_amount"],
            "balance": stats["balance"],
            "overdue_count": stats["overdue_count"],
        })

    combined = people_results + unlinked_debts
    combined.sort(key=lambda x: (x["balance"], x["active_count"]), reverse=True)
    return combined


def get_debt(db: Session, actor: User, debt_id: int) -> dict:
    debt = db.get(Debt, debt_id)
    if debt is None:
        raise ApiError("La deuda no existe.", 404)
    _assert_access(actor, debt)
    return serialize_debt(db, debt, include_payments=True)


def create_debt(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id, device, product, description = _target_fields(db, actor, data)
    creditor_person_id, creditor_name = _creditor_fields(db, data, store_id)
    total_amount = to_money(
        data.get("total_amount"),
        "El monto total de la deuda",
        minimum=0.01,
    )
    due_date = _parse_date(data.get("due_date"))
    notes = optional_text(data, "notes", "Las notas", 2000)
    purchase_id = parse_optional_int(data.get("purchase_id"), "purchase_id", 1)

    debt = Debt(
        store_id=store_id,
        device_id=device.id if device else None,
        catalog_product_id=product.id if product else None,
        purchase_id=purchase_id,
        creditor_person_id=creditor_person_id,
        creditor_name=creditor_name,
        description=description,
        total_amount=total_amount,
        due_date=due_date,
        notes=notes,
        created_by=actor.id,
    )
    db.add(debt)
    db.flush()

    initial_payment = to_money(
        data.get("initial_payment"),
        "El abono inicial",
        minimum=0,
    )
    if initial_payment > 0:
        method = validate_choice(
            str(data.get("initial_payment_method", "efectivo")),
            PAYMENT_METHODS,
            "El método del abono inicial",
            "initial_payment_method",
        )
        _add_payment(
            db,
            actor,
            debt,
            amount=initial_payment,
            payment_method=method,
            notes="Abono inicial",
        )

    _device_event(
        db,
        debt=debt,
        actor=actor,
        description=(
            f"Deuda registrada: {debt.description} · {debt.creditor_name} "
            f"· ${_money(debt.total_amount):,.0f}"
        ).replace(",", "."),
        metadata={
            "debt_id": debt.id,
            "total_amount": str(debt.total_amount),
            "creditor_name": debt.creditor_name,
        },
    )
    log_audit(
        db,
        user=actor,
        action="create_debt",
        entity_type="debt",
        entity_id=debt.id,
        store_id=store_id,
        details={
            "description": debt.description,
            "creditor_name": debt.creditor_name,
            "total_amount": str(debt.total_amount),
            "device_id": debt.device_id,
            "catalog_product_id": debt.catalog_product_id,
        },
    )
    db.flush()
    return serialize_debt(db, debt, include_payments=True)


def update_debt(
    db: Session,
    actor: User,
    debt_id: int,
    data: dict[str, Any],
) -> dict:
    debt = db.get(Debt, debt_id)
    if debt is None:
        raise ApiError("La deuda no existe.", 404)
    _assert_access(actor, debt)

    if "creditor_person_id" in data or "creditor_name" in data:
        person_id, name = _creditor_fields(db, data, debt.store_id)
        debt.creditor_person_id = person_id
        debt.creditor_name = name
    if "description" in data:
        debt.description = require_text(
            data, "description", "La descripción", 2, 200
        )
    if "total_amount" in data:
        total = to_money(
            data.get("total_amount"),
            "El monto total de la deuda",
            minimum=0.01,
        )
        if total < _money(debt.paid_amount):
            raise ApiError(
                "El monto no puede ser menor que lo ya abonado.",
                422,
                {"total_amount": "Monto menor a los abonos registrados."},
            )
        debt.total_amount = total
    if "due_date" in data:
        debt.due_date = _parse_date(data.get("due_date"))
    if "notes" in data:
        debt.notes = optional_text(data, "notes", "Las notas", 2000)

    log_audit(
        db,
        user=actor,
        action="update_debt",
        entity_type="debt",
        entity_id=debt.id,
        store_id=debt.store_id,
        details={"description": debt.description, "total_amount": str(debt.total_amount)},
    )
    db.flush()
    return serialize_debt(db, debt, include_payments=True)


def delete_debt(db: Session, actor: User, debt_id: int) -> None:
    debt = db.get(Debt, debt_id)
    if debt is None:
        raise ApiError("La deuda no existe.", 404)
    _assert_access(actor, debt)
    payments = db.execute(
        select(func.count(DebtPayment.id)).where(DebtPayment.debt_id == debt.id)
    ).scalar_one()
    if payments:
        raise ApiError(
            "No se puede eliminar una deuda con abonos registrados.",
            409,
        )
    if debt.purchase_id:
        raise ApiError(
            "Esta deuda nace de una compra de usados; no se elimina por separado.",
            409,
        )
    debt.deleted_at = _now()
    log_audit(
        db,
        user=actor,
        action="delete_debt",
        entity_type="debt",
        entity_id=debt.id,
        store_id=debt.store_id,
        details={"description": debt.description},
    )


def register_payment(
    db: Session,
    actor: User,
    debt_id: int,
    data: dict[str, Any],
) -> dict:
    debt = db.scalars(
        select(Debt).where(Debt.id == debt_id).with_for_update()
    ).first()
    if debt is None:
        raise ApiError("La deuda no existe.", 404)
    _assert_access(actor, debt)

    amount = to_money(data.get("amount"), "El abono", minimum=0.01)
    method = validate_choice(
        str(data.get("payment_method", "efectivo")),
        PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )
    notes = optional_text(data, "notes", "Las notas", 2000)
    _add_payment(
        db,
        actor,
        debt,
        amount=amount,
        payment_method=method,
        notes=notes,
    )
    db.flush()
    return serialize_debt(db, debt, include_payments=True)
