"""Apartados: un equipo reservado una semana con un abono.

- Al apartar, el equipo pasa a "apartado" y el abono entra a la caja del día.
- Al entregar, la venta descuenta el abono de lo que falta por pagar.
- Si se vence o se cancela, el equipo vuelve al stock. El abono no se devuelve:
  queda como saldo del cliente y solo sirve para accesorios.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import Device, DeviceEvent, Layaway, Person, Sale, Setting, Store, User
from services import cash_service
from services.device_identity import serial_label
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import _device_summary, aware, iso, money, serialize_person, serialize_store
from utils.validations import (
    PAYMENT_METHODS,
    optional_text,
    parse_optional_int,
    require_int,
    require_text,
    to_money,
    validate_choice,
)

logger = logging.getLogger(__name__)

LAYAWAY_DAYS = 7
STATUSES = ("activo", "completado", "vencido", "cancelado", "anulado")
STATUS_LABELS = {
    "activo": "Apartado",
    "completado": "Entregado",
    "vencido": "Vencido",
    "cancelado": "Cancelado",
    "anulado": "Anulado",
}
CREDIT_STATUSES = ("vencido", "cancelado")
EXPIRY_INTERVAL_SECONDS = 120


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _pesos(value: Any) -> str:
    return f"$ {_money(value):,.0f}".replace(",", ".")


def number_of(row: Layaway) -> str:
    return f"AP-{int(row.id):06d}"


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def _used_credit(db: Session, layaway_ids: list[int]) -> dict[int, Decimal]:
    if not layaway_ids:
        return {}
    rows = db.execute(
        select(Sale.layaway_id, func.sum(Sale.deposit_total))
        .where(
            Sale.layaway_id.in_(layaway_ids),
            Sale.status == "completada",
            Sale.deleted_at.is_(None),
        )
        .group_by(Sale.layaway_id)
    ).all()
    return {int(layaway_id): _money(total) for layaway_id, total in rows}


def credit_balance(db: Session, row: Layaway) -> Decimal:
    if row.status not in CREDIT_STATUSES:
        return Decimal("0")
    return _money(row.deposit_amount) - _used_credit(db, [row.id]).get(int(row.id), Decimal("0"))


def _serialize(db: Session, row: Layaway, *, used: Optional[Decimal] = None) -> dict:
    device = db.get(Device, row.device_id)
    person = db.get(Person, row.person_id)
    store = db.get(Store, row.store_id)
    creator = db.get(User, row.created_by)
    closer = db.get(User, row.closed_by) if row.closed_by else None
    sale = db.get(Sale, row.sale_id) if row.sale_id else None
    if used is None:
        used = _used_credit(db, [row.id]).get(int(row.id), Decimal("0"))
    deposit = _money(row.deposit_amount)
    has_credit = row.status in CREDIT_STATUSES
    summary = _device_summary(device)
    if summary:
        summary.pop("purchase_price", None)  # el vendedor no ve costos
    return {
        "id": row.id,
        "number": number_of(row),
        "store_id": row.store_id,
        "store_name": store.name if store else None,
        "device_id": row.device_id,
        "device": summary,
        "device_serial_label": serial_label(device.imei) if device else None,
        "person_id": row.person_id,
        "person": serialize_person(person) if person else None,
        "agreed_price": money(row.agreed_price),
        "deposit_amount": money(deposit),
        "trade_in_description": row.trade_in_description,
        "trade_in_value": money(row.trade_in_value),
        "balance": money(_money(row.agreed_price) - deposit - _money(row.trade_in_value)),
        "payment_method": row.payment_method,
        "payment_breakdown": row.payment_breakdown or {},
        "notes": row.notes,
        "status": row.status,
        "status_label": STATUS_LABELS.get(row.status, row.status),
        "expires_at": iso(row.expires_at),
        "credit_used": money(used if has_credit else 0),
        "credit_balance": money(deposit - used if has_credit else 0),
        "sale_id": row.sale_id,
        "sale_receipt_number": sale.receipt_number if sale else None,
        "closed_at": iso(row.closed_at),
        "closed_by_name": closer.full_name if closer else None,
        "close_reason": row.close_reason,
        "created_by_name": creator.full_name if creator else None,
        "created_at": iso(row.created_at),
        "receipt_path": f"/apartados/{row.id}/recibo",
    }


def _get(db: Session, actor: User, layaway_id: int, *, lock: bool = False) -> Layaway:
    stmt = select(Layaway).where(Layaway.id == layaway_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    row = db.scalars(stmt).first()
    if row is None:
        raise ApiError("El apartado no existe.", 404)
    if actor.role != "superadministrador" and int(row.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este apartado.", 403)
    return row


def get_layaway(db: Session, actor: User, layaway_id: int) -> dict:
    from services.sales_service import _device_payload

    row = _get(db, actor, layaway_id)
    payload = _serialize(db, row)
    device = db.get(Device, row.device_id)
    payload["sale_item"] = _device_payload(device) if device else None
    return payload


def list_layaways(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 200,
) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    scope = [Layaway.store_id == scope_store] if scope_store is not None else []
    stmt = (
        select(Layaway)
        .join(Device, Device.id == Layaway.device_id)
        .join(Person, Person.id == Layaway.person_id)
        .where(*scope)
    )
    if status == "saldo":
        stmt = stmt.where(Layaway.status.in_(CREDIT_STATUSES))
    elif status:
        stmt = stmt.where(
            Layaway.status == validate_choice(status, STATUSES, "El estado del apartado", "status")
        )
    if search:
        term = search.strip().lower()
        text = func.lower(
            func.concat_ws(
                " ", Device.brand, Device.model, Device.imei, Person.first_name,
                Person.last_name, Person.document_number, Person.phone,
            )
        )
        conditions = [text.contains(term, autoescape=True)]
        digits = term.removeprefix("ap-").lstrip("0")
        if digits.isdigit() and len(digits) <= 9:
            conditions.append(Layaway.id == int(digits))
        stmt = stmt.where(or_(*conditions))
    rows = db.scalars(
        stmt.order_by(Layaway.created_at.desc(), Layaway.id.desc()).limit(limit)
    ).all()
    used = _used_credit(db, [int(row.id) for row in rows])
    items = [_serialize(db, row, used=used.get(int(row.id), Decimal("0"))) for row in rows]
    if status == "saldo":
        items = [item for item in items if item["credit_balance"] > 0]

    active_count, active_total = db.execute(
        select(func.count(Layaway.id), func.coalesce(func.sum(Layaway.deposit_amount), 0)).where(
            Layaway.status == "activo", *scope
        )
    ).one()
    soon = db.execute(
        select(func.count(Layaway.id)).where(
            Layaway.status == "activo", Layaway.expires_at <= _now() + timedelta(days=2), *scope
        )
    ).scalar_one()
    credit_total = db.execute(
        select(func.coalesce(func.sum(Layaway.deposit_amount), 0)).where(
            Layaway.status.in_(CREDIT_STATUSES), *scope
        )
    ).scalar_one()
    credit_used = db.execute(
        select(func.coalesce(func.sum(Sale.deposit_total), 0))
        .select_from(Sale)
        .join(Layaway, Layaway.id == Sale.layaway_id)
        .where(
            Layaway.status.in_(CREDIT_STATUSES),
            Sale.status == "completada",
            Sale.deleted_at.is_(None),
            *scope,
        )
    ).scalar_one()
    return {
        "items": items,
        "summary": {
            "active_count": int(active_count or 0),
            "active_deposits": money(active_total),
            "expiring_soon": int(soon or 0),
            "credit_balance": money(_money(credit_total) - _money(credit_used)),
        },
    }


# ---------------------------------------------------------------------------
# Operaciones
# ---------------------------------------------------------------------------
def _event(db: Session, row: Layaway, description: str, *, user_id=None, sale_id=None) -> None:
    db.add(
        DeviceEvent(
            device_id=row.device_id,
            store_id=row.store_id,
            user_id=user_id,
            person_id=row.person_id,
            event_type="cambio_estado",
            description=description,
            sale_id=sale_id,
            event_metadata={"layaway_id": int(row.id), "status": row.status},
        )
    )


def _locked_device(db: Session, device_id: int) -> Device:
    device = db.scalars(
        select(Device)
        .where(Device.id == device_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if device is None or device.deleted_at is not None:
        raise ApiError("El equipo no existe.", 404)
    return device


def _release_device(db: Session, row: Layaway) -> None:
    device = _locked_device(db, int(row.device_id))
    if device.status == "apartado":
        device.status = "en_stock"


def create_layaway(db: Session, actor: User, data: dict[str, Any]) -> dict:
    from services.sales_service import _payment_breakdown, _resolve_buyer

    store_id = resolve_store_for_actor(
        db, actor, data.get("store_id"), required=True, active=True
    )
    store = db.get(Store, store_id)
    cash_service.assert_cash_open(db, store)

    device = _locked_device(db, require_int(data, "device_id", "El equipo"))
    if int(device.store_id) != int(store_id):
        raise ApiError("El equipo no pertenece a esta tienda.", 403)
    if device.status != "en_stock":
        raise ApiError(
            "El equipo ya no está disponible para apartar.",
            409,
            {"device_id": f"Estado actual: {device.status}."},
        )
    person = _resolve_buyer(db, actor, store_id, data)
    if person is None:
        raise ApiError(
            "Selecciona o registra al cliente que aparta el equipo.",
            422,
            {"person_id": "El cliente es obligatorio."},
        )

    price = to_money(data.get("agreed_price"), "El precio de venta", minimum=0.01)
    deposit = to_money(data.get("deposit_amount"), "El abono", minimum=0.01)
    trade_value = to_money(data.get("trade_in_value") or 0, "El valor estimado del equipo recibido")
    trade_description = optional_text(
        data, "trade_in_description", "El equipo que entrega", 200
    )
    if trade_value > 0 and not trade_description:
        raise ApiError(
            "Escribe qué equipo va a entregar el cliente.",
            422,
            {"trade_in_description": "Marca y modelo del equipo."},
        )
    if trade_description and trade_value <= 0:
        raise ApiError(
            "Escribe en cuánto se recibiría el equipo del cliente.",
            422,
            {"trade_in_value": "Valor estimado."},
        )
    if deposit + trade_value > price:
        raise ApiError(
            "El abono y el equipo recibido no pueden superar el precio de venta.",
            422,
            {"deposit_amount": f"Máximo: {_pesos(price - trade_value)}."},
        )
    method = validate_choice(
        str(data.get("payment_method") or "efectivo"),
        PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )
    breakdown = _payment_breakdown(data, method=method, total=deposit)

    now = _now()
    row = Layaway(
        store_id=store_id,
        device_id=device.id,
        person_id=person.id,
        agreed_price=price,
        deposit_amount=deposit,
        payment_method=method,
        payment_breakdown=breakdown,
        trade_in_description=trade_description,
        trade_in_value=trade_value,
        notes=optional_text(data, "notes", "Las notas", 1000),
        status="activo",
        expires_at=now + timedelta(days=LAYAWAY_DAYS),
        created_by=actor.id,
        created_at=now,
    )
    db.add(row)
    device.status = "apartado"
    db.flush()

    name = f"{person.first_name} {person.last_name}".strip()
    cash_service.add_movements(
        db,
        actor,
        store,
        movement_type="ingreso",
        concept=f"Abono apartado {number_of(row)} · {name}",
        method=method,
        breakdown=breakdown,
        total=deposit,
        reference_type="layaway",
        reference_id=row.id,
    )
    _event(
        db,
        row,
        f"Equipo apartado ({number_of(row)}) por {name}. "
        f"Precio {_pesos(price)}, abono {_pesos(deposit)}.",
        user_id=actor.id,
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_layaway",
        entity_type="layaway",
        entity_id=row.id,
        store_id=store_id,
        details={
            "device_id": device.id,
            "agreed_price": str(price),
            "deposit_amount": str(deposit),
            "trade_in_value": str(trade_value),
        },
    )
    return _serialize(db, row)


def _close(db: Session, actor: Optional[User], row: Layaway, status: str, reason: Optional[str]) -> None:
    row.status = status
    row.closed_at = _now()
    row.closed_by = actor.id if actor else None
    row.close_reason = reason
    _release_device(db, row)


def _assert_active(row: Layaway) -> None:
    if row.status != "activo":
        raise ApiError(
            "Este apartado ya está cerrado.",
            409,
            {"status": STATUS_LABELS.get(row.status, row.status)},
        )


def cancel_layaway(db: Session, actor: User, layaway_id: int, data: dict[str, Any]) -> dict:
    """El cliente desiste antes de la semana: el abono queda como saldo."""
    row = _get(db, actor, layaway_id, lock=True)
    _assert_active(row)
    reason = require_text(data, "reason", "El motivo", 5, 300)
    _close(db, actor, row, "cancelado", reason)
    _event(
        db,
        row,
        f"Apartado {number_of(row)} cancelado: el equipo vuelve a estar disponible. "
        f"Saldo para accesorios: {_pesos(row.deposit_amount)}. Motivo: {reason}",
        user_id=actor.id,
    )
    db.flush()
    log_audit(
        db, user=actor, action="cancel_layaway", entity_type="layaway",
        entity_id=row.id, store_id=row.store_id, details={"reason": reason},
    )
    return _serialize(db, row)


def void_layaway(db: Session, actor: User, layaway_id: int, data: dict[str, Any]) -> dict:
    """Corrige un registro equivocado: el abono sale de la caja y no deja saldo."""
    row = _get(db, actor, layaway_id, lock=True)
    _assert_active(row)
    reason = require_text(data, "reason", "El motivo", 5, 300)
    store = db.get(Store, row.store_id)
    cash_service.add_movements(
        db,
        actor,
        store,
        movement_type="egreso",
        concept=f"Anulación apartado {number_of(row)}",
        method=row.payment_method,
        breakdown=row.payment_breakdown,
        total=_money(row.deposit_amount),
        reference_type="layaway",
        reference_id=row.id,
    )
    _close(db, actor, row, "anulado", reason)
    _event(
        db, row, f"Apartado {number_of(row)} anulado por error de registro. Motivo: {reason}",
        user_id=actor.id,
    )
    db.flush()
    log_audit(
        db, user=actor, action="void_layaway", entity_type="layaway",
        entity_id=row.id, store_id=row.store_id, details={"reason": reason},
    )
    return _serialize(db, row)


# ---------------------------------------------------------------------------
# Enlace con las ventas
# ---------------------------------------------------------------------------
def prepare_for_sale(
    db: Session, actor: User, store_id: int, raw_id: Any, buyer: Optional[Person]
) -> Optional[Layaway]:
    """Bloquea el apartado y libera su equipo para que la venta lo pueda tomar."""
    if raw_id in (None, ""):
        return None
    row = _get(db, actor, require_int({"layaway_id": raw_id}, "layaway_id", "El apartado"), lock=True)
    if int(row.store_id) != int(store_id):
        raise ApiError("El apartado es de otra tienda.", 403)
    if buyer is None or int(buyer.id) != int(row.person_id):
        raise ApiError(
            "La venta debe quedar a nombre del cliente que hizo el apartado.",
            422,
            {"person_id": "Usa el cliente del apartado."},
        )
    if row.status == "activo":
        _release_device(db, row)
        db.flush()
    elif credit_balance(db, row) <= 0:
        raise ApiError("Este apartado no tiene saldo disponible.", 409)
    return row


def deposit_for_sale(
    db: Session, row: Layaway, prepared: list[dict], *, available: Decimal,
    global_discount: Decimal, has_debt: bool,
) -> Decimal:
    """Cuánto del abono se descuenta de esta venta."""
    if row.status == "activo":
        if int(row.device_id) not in {item["device_id"] for item in prepared}:
            raise ApiError(
                "La venta no incluye el equipo apartado.",
                422,
                {"items": "Agrega el equipo del apartado."},
            )
        deposit = _money(row.deposit_amount)
        # Con deuda pendiente el equipo no se cobra en caja, por eso ahí se
        # descuenta hasta donde alcance.
        if deposit > available and not has_debt:
            raise ApiError(
                "El abono supera lo que falta por pagar.",
                422,
                {"layaway_id": f"Abono: {_pesos(deposit)}. Por pagar: {_pesos(available)}."},
            )
        return min(deposit, max(available, Decimal("0")))

    accessories = sum(
        (
            item["line_total"]
            for item in prepared
            if item["type"] == "product" and not item["is_gift"]
        ),
        Decimal("0"),
    ) - global_discount
    if accessories <= 0:
        raise ApiError(
            "El saldo del apartado solo se puede usar en accesorios.",
            422,
            {"items": "Agrega al menos un accesorio."},
        )
    return min(credit_balance(db, row), accessories, available)


def complete_with_sale(db: Session, actor: User, row: Layaway, sale: Sale) -> None:
    if row.status != "activo":
        return
    row.status = "completado"
    row.sale_id = sale.id
    row.closed_at = _now()
    row.closed_by = actor.id
    _event(
        db, row, f"Apartado {number_of(row)} entregado en la venta {sale.receipt_number}.",
        user_id=actor.id, sale_id=sale.id,
    )


def reopen_after_cancel(db: Session, actor: User, sale: Sale) -> None:
    """Al anular la venta, el apartado vuelve a como estaba. El saldo usado en
    accesorios se recupera solo, porque se calcula con las ventas completadas."""
    if not sale.layaway_id:
        return
    row = db.scalars(
        select(Layaway).where(Layaway.id == sale.layaway_id).with_for_update()
    ).first()
    if row is None or row.status != "completado" or int(row.sale_id or 0) != int(sale.id):
        return
    row.status = "activo"
    row.sale_id = None
    row.closed_at = None
    row.closed_by = None
    device = db.get(Device, row.device_id)
    device.status = "apartado"
    _event(
        db, row,
        f"Se anuló la venta {sale.receipt_number}: el apartado {number_of(row)} vuelve a estar activo.",
        user_id=actor.id, sale_id=sale.id,
    )


# ---------------------------------------------------------------------------
# Vencimiento
# ---------------------------------------------------------------------------
def expire_due(db: Session) -> list[dict]:
    """Vence los apartados que cumplieron la semana. Quien llama hace el commit."""
    rows = db.scalars(
        select(Layaway)
        .where(Layaway.status == "activo", Layaway.expires_at <= _now())
        .order_by(Layaway.expires_at)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
        .limit(100)
    ).all()
    expired = []
    for row in rows:
        _close(db, None, row, "vencido", None)
        _event(
            db,
            row,
            f"Se venció el apartado {number_of(row)}: el equipo vuelve a estar disponible. "
            f"Saldo para accesorios: {_pesos(row.deposit_amount)}.",
        )
        db.flush()
        expired.append(_serialize(db, row))
    return expired


def run_expiry() -> int:
    from database import session_scope

    with session_scope() as db:
        expired = expire_due(db)
        db.commit()
        for layaway in expired:
            notify_expired(db, layaway)
    return len(expired)


_worker_lock = threading.Lock()
_worker_pid: Optional[int] = None


def start_expiry_worker() -> None:
    """Un hilo por proceso. El bloqueo de fila evita vencer dos veces lo mismo."""
    global _worker_pid
    if _worker_pid == os.getpid():
        return
    with _worker_lock:
        if _worker_pid == os.getpid():
            return
        _worker_pid = os.getpid()

    def loop() -> None:
        while True:
            try:
                run_expiry()
            except Exception:  # noqa: BLE001
                logger.exception("No se pudieron revisar los apartados vencidos")
            time.sleep(EXPIRY_INTERVAL_SECONDS)

    threading.Thread(target=loop, name="layaway-expiry", daemon=True).start()


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
def _message(db: Session, layaway: dict, title: str, extra: list[str]) -> str:
    from services import telegram_service as tg

    e = tg._e
    device = layaway.get("device") or {}
    specs = tg._device_specs(device)
    lines = [
        f"{title} · {e(layaway.get('store_name'))}",
        f"Apartado <b>{e(layaway['number'])}</b>",
        f"Equipo: {e(device.get('brand'))} {e(device.get('model'))}" + (f" · {specs}" if specs else ""),
        f"{e(layaway.get('device_serial_label') or 'IMEI')}: {e(device.get('imei'))}",
        f"Cliente: {tg._person_line(layaway.get('person')) or '—'}",
        f"Precio: {tg._money(layaway['agreed_price'])} · Abono: {tg._money(layaway['deposit_amount'])}",
    ]
    if layaway.get("trade_in_value"):
        lines.append(
            f"Entrega: {e(layaway['trade_in_description'])}"
            f" por {tg._money(layaway['trade_in_value'])} (estimado)"
        )
    return "\n".join(lines + extra)


def notify_created(db: Session, layaway: dict) -> None:
    from services import telegram_service as tg

    try:
        tz_name = tg._store_tz(layaway["store_id"], db)
        text = _message(
            db,
            layaway,
            "🔖 <b>Equipo apartado</b>",
            [
                f"Pago: {tg._breakdown_text(layaway['payment_method'], layaway['payment_breakdown'])}",
                f"Falta: {tg._money(layaway['balance'])}",
                f"Vence: {tg._e(tg._time_label(layaway['expires_at'], tz_name))}",
                f"Registró: {tg._e(layaway.get('created_by_name') or '—')}",
            ],
        )
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de apartado")
        return
    tg._notify(db, layaway["store_id"], text)


def notify_expired(db: Session, layaway: dict) -> None:
    from services import telegram_service as tg

    try:
        text = _message(
            db,
            layaway,
            "⏰ <b>Se venció un apartado</b>",
            [
                "El equipo ya está disponible para la venta.",
                f"Saldo del cliente para accesorios: <b>{tg._money(layaway['credit_balance'])}</b>",
            ],
        )
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de apartado vencido")
        return
    tg._notify(db, layaway["store_id"], text)


# ---------------------------------------------------------------------------
# Recibo de separado
# ---------------------------------------------------------------------------
def get_receipt_payload(
    db: Session, actor: User, layaway_id: int, width_override: Optional[int] = None
) -> dict:
    row = _get(db, actor, layaway_id)
    store = db.get(Store, row.store_id)
    settings = {
        item.key: item.value
        for item in db.scalars(
            select(Setting)
            .where(or_(Setting.store_id == store.id, Setting.store_id.is_(None)))
            .order_by(Setting.store_id.asc().nulls_first())
        )
    }
    width = parse_optional_int(settings.get("ticket_width_mm"), "ticket_width_mm", 58, 80)
    if width_override is not None:
        width = width_override
    if width not in (58, 80):
        width = 80
    tz = ZoneInfo(store.timezone or Config.STORE_TIMEZONE)
    return {
        "layaway": _serialize(db, row),
        "store": serialize_store(store),
        "ticket_width_mm": width,
        "ticket_logo": settings.get("ticket_logo", ""),
        "legal_name": settings.get("ticket_legal_name", ""),
        "tax_id": settings.get("ticket_tax_id", ""),
        "layaway_days": LAYAWAY_DAYS,
        "created_local": aware(row.created_at).astimezone(tz),
        "expires_local": aware(row.expires_at).astimezone(tz),
    }
