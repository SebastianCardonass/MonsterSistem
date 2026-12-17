"""Alertas de mantenimientos vencidos y préstamos con más de N días."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import (
    AlertState,
    Device,
    Loan,
    LoanItem,
    MaintenanceOrder,
    Person,
    RepairType,
    Store,
    Technician,
    User,
)
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import aware
from utils.validations import optional_text, require_text, validate_choice
from utils.permissions import has_permission

ALERT_TYPES = ("mantenimiento", "prestamo")
ALERT_STATUSES = ("pendiente", "contactado", "pospuesto", "resuelto")
ACTIVE_LOAN_STATUSES = ("pendiente_recepcion", "abierto")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _state_map(db: Session, user_id: int) -> dict[tuple[str, str], AlertState]:
    rows = db.scalars(
        select(AlertState).where(AlertState.user_id == user_id)
    ).all()
    return {(row.alert_type, row.alert_key): row for row in rows}


def _state_payload(state: Optional[AlertState], now: datetime) -> tuple[str, Optional[str], Optional[datetime]]:
    """Devuelve estado efectivo, nota y fecha pospuesta."""
    if state is None:
        return "pendiente", None, None
    postponed = aware(state.postponed_until)
    if state.status == "pospuesto" and postponed is not None and postponed <= now:
        return "pendiente", state.note, None
    return state.status, state.note, state.postponed_until


def _parse_datetime(value: Any, field: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ApiError(
            "La fecha de aplazamiento es obligatoria.",
            422,
            {field: "Indica hasta cuándo se pospone."},
        )
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ApiError(
            "La fecha de aplazamiento no es válida.",
            422,
            {field: "Usa una fecha y hora válidas."},
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _visible_alert(user_id: int, alert_type: str, key, now: datetime):
    return ~select(AlertState.id).where(
        AlertState.user_id == user_id,
        AlertState.alert_type == alert_type,
        AlertState.alert_key == key,
        or_(
            AlertState.status == "resuelto",
            (AlertState.status == "pospuesto") & (AlertState.postponed_until > now),
        ),
    ).exists()


def _maintenance_candidates(user_id: int, scope_store: Optional[int], now: datetime):
    stmt = select(MaintenanceOrder).where(
        MaintenanceOrder.status == "en_servicio",
        MaintenanceOrder.due_at < now,
        or_(
            MaintenanceOrder.postponed_until.is_(None),
            MaintenanceOrder.postponed_until <= now,
        ),
        _visible_alert(user_id, "mantenimiento", func.concat("maintenance:", MaintenanceOrder.id), now),
    )
    if scope_store is not None:
        stmt = stmt.where(MaintenanceOrder.store_id == scope_store)
    return stmt


def _maintenance_alerts(db: Session, stmt, states, now: datetime) -> list[dict]:
    orders = db.scalars(stmt.order_by(MaintenanceOrder.due_at.asc())).all()

    alerts: list[dict] = []
    for order in orders:
        key = f"maintenance:{order.id}"
        state = states.get(("mantenimiento", key))
        status, note, postponed_until = _state_payload(state, now)

        device = db.get(Device, order.device_id) if order.device_id else None
        technician = db.get(Technician, order.technician_id)
        repair_type = db.get(RepairType, order.repair_type_id)
        store = db.get(Store, order.store_id)
        due_at = aware(order.due_at)
        hours_overdue = 0.0
        if due_at is not None:
            hours_overdue = round(max(0.0, (now - due_at).total_seconds() / 3600.0), 1)
        title = (
            f"{device.brand} {device.model}".strip() if device else "Equipo eliminado"
        )
        if device is not None:
            title = f"{title} · {device.imei}"
        subtitle = " · ".join(
            part
            for part in [
                technician.name if technician else None,
                repair_type.name if repair_type else None,
            ]
            if part
        )
        alerts.append(
            {
                "alert_type": "mantenimiento",
                "alert_key": key,
                "entity_id": order.id,
                "title": title,
                "subtitle": subtitle or "Mantenimiento en servicio",
                "store_id": order.store_id,
                "store_name": store.name if store else None,
                "due_at": order.due_at.isoformat() if order.due_at else None,
                "sent_at": order.sent_at.isoformat() if order.sent_at else None,
                "hours_overdue": hours_overdue,
                "days_overdue": int(hours_overdue // 24),
                "status": status,
                "note": note,
                "postponed_until": postponed_until.isoformat() if postponed_until else None,
                "severity": "danger",
                "url": f"/mantenimientos?order={order.id}",
                "detail": f"Venció hace {hours_overdue:g} horas",
            }
        )
    return alerts


def _loan_candidates(user_id: int, scope_store: Optional[int], now: datetime):
    cutoff_dt = now - timedelta(days=Config.LOAN_ALERT_DAYS)
    stmt = select(Loan).where(
        Loan.status.in_(ACTIVE_LOAN_STATUSES),
        or_(
            (Loan.loan_type == "persona")
            & Loan.due_date.is_not(None)
            & (Loan.due_date <= now),
            (Loan.loan_type != "persona") & (Loan.loan_date <= cutoff_dt),
        ),
        _visible_alert(user_id, "prestamo", func.concat("loan:", Loan.id), now),
    )
    if scope_store is not None:
        stmt = stmt.where(
            or_(
                Loan.origin_store_id == scope_store,
                Loan.destination_store_id == scope_store,
            )
        )
    return stmt


def _loan_alerts(db: Session, stmt, states, now: datetime) -> list[dict]:
    loans = db.scalars(stmt.order_by(Loan.loan_date.asc())).all()
    if not loans:
        return []

    ids = [loan.id for loan in loans]
    counts: dict[int, tuple[int, int]] = {}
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
        int(loan_id): (int(total), int(devices))
        for loan_id, total, devices in rows
    }

    alerts: list[dict] = []
    for loan in loans:
        key = f"loan:{loan.id}"
        state = states.get(("prestamo", key))
        status, note, postponed_until = _state_payload(state, now)

        origin = db.get(Store, loan.origin_store_id)
        destination = (
            db.get(Store, loan.destination_store_id)
            if loan.destination_store_id
            else None
        )
        person = db.get(Person, loan.person_id) if loan.person_id else None
        if person is not None:
            title = f"{person.first_name} {person.last_name}".strip()
            subtitle = f"Préstamo a persona · {person.document_number}"
        else:
            title = f"Préstamo a {destination.name}" if destination else "Préstamo entre tiendas"
            subtitle = "Entre tiendas"
        loan_date = aware(loan.loan_date)
        age_seconds = max(0.0, (now - loan_date).total_seconds()) if loan_date else 0.0
        days_open = int(age_seconds // 86400)
        if loan.loan_type == "persona" and loan.due_date is not None:
            due_at = loan.due_date
            due_dt = aware(loan.due_date)
            overdue_seconds = (
                max(0.0, (now - due_dt).total_seconds()) if due_dt else 0.0
            )
            detail = (
                f"Venció el {due_dt.strftime('%d/%m/%Y')} · "
                f"{days_open} días abierto"
            )
        else:
            due_at = loan.loan_date
            overdue_seconds = max(
                0.0, age_seconds - Config.LOAN_ALERT_DAYS * 86400
            )
            detail = (
                f"Abierto hace {days_open} días "
                f"(alerta desde {Config.LOAN_ALERT_DAYS})"
            )
        total_items, device_items = counts.get(loan.id, (0, 0))
        product_items = max(0, total_items - device_items)
        parts = []
        if device_items:
            parts.append(f"{device_items} " + ("equipo" if device_items == 1 else "equipos"))
        if product_items:
            parts.append(f"{product_items} " + ("producto" if product_items == 1 else "productos"))
        subtitle = f"{subtitle} · {' y '.join(parts) if parts else 'sin ítems'}"
        if origin is not None:
            subtitle += f" · desde {origin.name}"
        alerts.append(
            {
                "alert_type": "prestamo",
                "alert_key": key,
                "entity_id": loan.id,
                "title": title,
                "subtitle": subtitle,
                "store_id": loan.origin_store_id,
                "store_name": origin.name if origin else None,
                "destination_store_name": destination.name if destination else None,
                "due_at": due_at.isoformat() if due_at else None,
                "days_open": days_open,
                "hours_overdue": round(overdue_seconds / 3600.0, 1),
                "days_overdue": max(0, int(overdue_seconds // 86400)),
                "status": status,
                "note": note,
                "postponed_until": postponed_until.isoformat() if postponed_until else None,
                "severity": "danger",
                "url": f"/prestamos?loan={loan.id}",
                "detail": detail,
            }
        )
    return alerts


def get_alerts(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
) -> dict:
    scope = resolve_store_for_actor(db, actor, store_id)
    now = _now()
    states = _state_map(db, actor.id)
    maintenance = _maintenance_alerts(db, _maintenance_candidates(actor.id, scope, now), states, now)
    loans = _loan_alerts(db, _loan_candidates(actor.id, scope, now), states, now)
    return {
        "total": len(maintenance) + len(loans),
        "maintenance_count": len(maintenance),
        "loan_count": len(loans),
        "maintenance": maintenance,
        "loans": loans,
        "loan_alert_days": Config.LOAN_ALERT_DAYS,
        "generated_at": now.isoformat(),
    }


def get_summary(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
) -> dict:
    scope = resolve_store_for_actor(db, actor, store_id)
    now = _now()
    maintenance_query = _maintenance_candidates(actor.id, scope, now)
    loan_query = _loan_candidates(actor.id, scope, now)
    maintenance, loans = db.execute(select(
        select(func.count()).select_from(maintenance_query.subquery()).scalar_subquery(),
        select(func.count()).select_from(loan_query.subquery()).scalar_subquery(),
    )).one()
    return {
        "total": maintenance + loans,
        "maintenance": maintenance,
        "loans": loans,
        "loan_alert_days": Config.LOAN_ALERT_DAYS,
        "generated_at": now.isoformat(),
    }


def _assert_alert_access(
    db: Session,
    actor: User,
    alert_type: str,
    alert_key: str,
) -> dict:
    prefix, _, raw_id = alert_key.partition(":")
    expected = "maintenance" if alert_type == "mantenimiento" else "loan"
    if prefix != expected or not raw_id.isdigit():
        raise ApiError("La alerta no existe o ya no está disponible.", 404)
    entity_id = int(raw_id)

    if alert_type == "mantenimiento":
        order = db.get(MaintenanceOrder, entity_id)
        if order is None:
            raise ApiError("La orden de mantenimiento de la alerta no existe.", 404)
        if actor.role != "superadministrador" and int(order.store_id) != int(actor.store_id or 0):
            raise ApiError("No tienes acceso a esta alerta.", 403)
        return {"order": order, "entity_id": entity_id}

    loan = db.get(Loan, entity_id)
    if loan is None:
        raise ApiError("El préstamo de la alerta no existe.", 404)
    if actor.role != "superadministrador":
        store_id = int(actor.store_id or 0)
        if store_id not in (int(loan.origin_store_id), int(loan.destination_store_id or 0)):
            raise ApiError("No tienes acceso a esta alerta.", 403)
    return {"loan": loan, "entity_id": entity_id}


def set_state(db: Session, actor: User, data: dict[str, Any]) -> dict:
    alert_type = validate_choice(
        str(data.get("alert_type", "")),
        ALERT_TYPES,
        "El tipo de alerta",
        "alert_type",
    )
    alert_key = require_text(data, "alert_key", "La clave de la alerta", 5, 100)
    status = validate_choice(
        str(data.get("status", "")),
        ALERT_STATUSES,
        "El estado de la alerta",
        "status",
    )
    note = optional_text(data, "note", "La nota", 500)
    postponed_until = None
    if status == "pospuesto":
        postponed_until = _parse_datetime(data.get("postponed_until"), "postponed_until")
        if postponed_until <= _now():
            raise ApiError(
                "La fecha de aplazamiento debe ser futura.",
                422,
                {"postponed_until": "Elige una fecha posterior a hoy."},
            )

    entity = _assert_alert_access(db, actor, alert_type, alert_key)
    if alert_type == "mantenimiento":
        order: MaintenanceOrder = entity["order"]
        if status in ("contactado", "pospuesto") and order.status != "en_servicio":
            raise ApiError(
                "La orden ya no está en servicio; la alerta no se puede actualizar.",
                409,
                {"status": order.status},
            )
        if has_permission(actor, "maintenance"):
            if status == "contactado":
                if order.contacted_at is None:
                    order.contacted_at = _now()
                if note:
                    order.contact_note = note
            elif status == "pospuesto" and postponed_until is not None:
                order.postponed_until = postponed_until
    else:
        loan: Loan = entity["loan"]
        if status in ("contactado", "pospuesto") and loan.status not in ACTIVE_LOAN_STATUSES:
            raise ApiError(
                "El préstamo ya está cerrado; la alerta no se puede actualizar.",
                409,
                {"status": loan.status},
            )

    state = db.scalars(
        select(AlertState)
        .where(
            AlertState.user_id == actor.id,
            AlertState.alert_type == alert_type,
            AlertState.alert_key == alert_key,
        )
        .with_for_update()
    ).first()
    if state is None:
        state = AlertState(
            user_id=actor.id,
            alert_type=alert_type,
            alert_key=alert_key,
        )
        db.add(state)
    state.status = status
    state.note = note
    state.postponed_until = postponed_until
    db.flush()
    db.refresh(state)

    log_audit(
        db,
        user=actor,
        action="set_alert_state",
        entity_type="alert",
        entity_id=entity["entity_id"],
        details={
            "alert_type": alert_type,
            "alert_key": alert_key,
            "status": status,
            "note": note,
        },
    )
    return {
        "alert_type": alert_type,
        "alert_key": alert_key,
        "status": state.status,
        "note": state.note,
        "postponed_until": state.postponed_until.isoformat() if state.postponed_until else None,
        "updated_at": state.updated_at.isoformat() if state.updated_at else None,
    }
