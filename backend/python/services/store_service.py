"""Lógica de tiendas."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import Config
from models import CatalogProduct, Device, InvoiceSequence, StockLevel, Store, User
from utils.audit import log_audit
from utils.errors import ApiError
from utils.validations import (
    normalize_email,
    optional_text,
    parse_bool,
    require_text,
    validate_email,
    validate_phone,
    validate_store_code,
)


def list_stores(db: Session, user: User, include_inactive: bool = False) -> list[Store]:
    stmt = select(Store).where(Store.deleted_at.is_(None))
    if user.role != "superadministrador":
        stmt = stmt.where(Store.id == user.store_id)
    elif not include_inactive:
        stmt = stmt.where(Store.is_active.is_(True))
    return list(db.scalars(stmt.order_by(Store.name)))


def get_store(db: Session, store_id: int) -> Store:
    store = db.get(Store, store_id)
    if store is None or store.deleted_at is not None:
        raise ApiError("La tienda no existe.", 404)
    return store


def resolve_store_for_actor(
    db: Session,
    actor: User,
    requested_store_id: Optional[int] = None,
    *,
    required: bool = False,
    active: bool = False,
) -> Optional[int]:
    """
    Resuelve la tienda permitida para un actor.

    - Superadministrador: puede elegir cualquier tienda.
    - Administrador/vendedor: siempre queda atado a su propia tienda.
    - required=True exige una tienda concreta (útil para escrituras).
    - active=True exige que la tienda esté activa.
    """
    requested = int(requested_store_id) if requested_store_id not in (None, "") else None

    if actor.role == "superadministrador":
        store_id = requested
        if store_id is None:
            if required:
                raise ApiError(
                    "Selecciona la tienda sobre la que vas a trabajar.",
                    422,
                    {"store_id": "La tienda es obligatoria."},
                )
            return None
    else:
        if requested is not None and requested != int(actor.store_id or 0):
            raise ApiError("No tienes acceso a datos de otra tienda.", 403)
        store_id = actor.store_id

    store = get_store(db, store_id)
    if active and not store.is_active:
        raise ApiError(
            "La tienda seleccionada está inactiva.",
            422,
            {"store_id": "Tienda inactiva."},
        )
    return store.id


def _assert_unique_name(db: Session, name: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(Store.id).where(
        func.lower(Store.name) == name.lower(),
        Store.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(Store.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError("Ya existe una tienda con ese nombre.", 409, {"name": "Nombre duplicado."})


def _assert_unique_code(db: Session, code: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(Store.id).where(Store.code == code, Store.deleted_at.is_(None))
    if exclude_id:
        stmt = stmt.where(Store.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError("Ya existe una tienda con ese código.", 409, {"code": "Código duplicado."})


def create_store(db: Session, actor: User, data: dict[str, Any]) -> Store:
    name = require_text(data, "name", "El nombre de la tienda", 2, 120)
    code = validate_store_code(str(data.get("code", "")))
    address = optional_text(data, "address", "La dirección", 200)
    phone = validate_phone(optional_text(data, "phone", "El teléfono", 30))
    email_raw = optional_text(data, "email", "El correo", 150)
    email = validate_email(email_raw) if email_raw else None

    _assert_unique_name(db, name)
    _assert_unique_code(db, code)

    store = Store(
        name=name,
        code=code,
        address=address,
        phone=phone,
        email=normalize_email(email) if email else None,
        timezone=Config.STORE_TIMEZONE,
        is_active=True,
    )
    db.add(store)
    db.flush()

    db.add(InvoiceSequence(store_id=store.id, prefix=code, next_number=1))

    product_ids = db.scalars(
        select(CatalogProduct.id).where(CatalogProduct.deleted_at.is_(None))
    ).all()
    for product_id in product_ids:
        db.add(StockLevel(store_id=store.id, catalog_product_id=product_id, quantity=0, min_quantity=0))

    log_audit(
        db,
        user=actor,
        action="create_store",
        entity_type="store",
        entity_id=store.id,
        store_id=store.id,
        details={"name": name, "code": code},
    )
    return store


def update_store(db: Session, actor: User, store: Store, data: dict[str, Any]) -> Store:
    if "name" in data:
        name = require_text(data, "name", "El nombre de la tienda", 2, 120)
        _assert_unique_name(db, name, exclude_id=store.id)
        store.name = name

    if "address" in data:
        store.address = optional_text(data, "address", "La dirección", 200)

    if "phone" in data:
        store.phone = validate_phone(optional_text(data, "phone", "El teléfono", 30))

    if "email" in data:
        raw = optional_text(data, "email", "El correo", 150)
        store.email = validate_email(raw) if raw else None

    if "is_active" in data:
        store.is_active = parse_bool(data.get("is_active"), default=store.is_active)

    if "inventory_without_expense" in data:
        store.inventory_without_expense = parse_bool(
            data.get("inventory_without_expense"), default=store.inventory_without_expense
        )

    log_audit(
        db,
        user=actor,
        action="update_store",
        entity_type="store",
        entity_id=store.id,
        store_id=store.id,
        details={key: str(value) for key, value in data.items() if key in {
            "name", "address", "phone", "email", "is_active", "inventory_without_expense",
        }},
    )
    return store


def delete_store(db: Session, actor: User, store: Store) -> None:
    active_users = db.execute(
        select(func.count(User.id)).where(
            User.store_id == store.id,
            User.deleted_at.is_(None),
            User.is_active.is_(True),
        )
    ).scalar_one()
    if active_users:
        raise ApiError(
            "No puedes eliminar una tienda con usuarios activos. Desactívalos o reasígnalos primero.",
            409,
        )

    devices = db.execute(
        select(func.count(Device.id)).where(Device.store_id == store.id, Device.deleted_at.is_(None))
    ).scalar_one()
    if devices:
        raise ApiError("No puedes eliminar una tienda que todavía tiene dispositivos registrados.", 409)

    store.is_active = False
    from datetime import datetime, timezone

    store.deleted_at = datetime.now(timezone.utc)
    log_audit(
        db,
        user=actor,
        action="delete_store",
        entity_type="store",
        entity_id=store.id,
        store_id=store.id,
        details={"name": store.name, "code": store.code},
    )
