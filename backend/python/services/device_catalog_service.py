"""Marcas y modelos editables de equipos (hoy: portátiles)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from models import DeviceCatalogOption, User
from utils.audit import log_audit
from utils.errors import ApiError
from utils.validations import optional_text, parse_bool, require_text, validate_choice

OPTION_TYPES = ("brand", "model")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def serialize_option(option: DeviceCatalogOption) -> dict:
    return {
        "id": option.id,
        "kind": option.kind,
        "option_type": option.option_type,
        "brand": option.brand,
        "name": option.name,
        "is_active": bool(option.is_active),
        "created_at": option.created_at.isoformat() if option.created_at else None,
        "updated_at": option.updated_at.isoformat() if option.updated_at else None,
    }


def list_options(
    db: Session,
    *,
    kind: str = "laptop",
    brand: Optional[str] = None,
    include_inactive: bool = False,
) -> dict:
    kind = (kind or "laptop").strip().lower()
    stmt = select(DeviceCatalogOption).where(
        DeviceCatalogOption.kind == kind,
        DeviceCatalogOption.deleted_at.is_(None),
    )
    if not include_inactive:
        stmt = stmt.where(DeviceCatalogOption.is_active.is_(True))
    if brand:
        wanted = brand.strip().lower()
        stmt = stmt.where(
            or_(
                func.lower(func.coalesce(DeviceCatalogOption.brand, "")) == wanted,
                and_(
                    DeviceCatalogOption.option_type == "brand",
                    func.lower(DeviceCatalogOption.name) == wanted,
                ),
            )
        )
    rows = db.scalars(
        stmt.order_by(
            DeviceCatalogOption.option_type,
            func.lower(func.coalesce(DeviceCatalogOption.brand, "")),
            func.lower(DeviceCatalogOption.name),
        )
    ).all()
    brands = [serialize_option(row) for row in rows if row.option_type == "brand"]
    models = [serialize_option(row) for row in rows if row.option_type == "model"]
    return {
        "kind": kind,
        "brands": brands,
        "models": models,
        "options": [serialize_option(row) for row in rows],
    }


def _assert_unique(
    db: Session,
    *,
    kind: str,
    option_type: str,
    brand: Optional[str],
    name: str,
    exclude_id: Optional[int] = None,
) -> None:
    stmt = select(DeviceCatalogOption.id).where(
        DeviceCatalogOption.kind == kind,
        DeviceCatalogOption.option_type == option_type,
        func.lower(DeviceCatalogOption.name) == name.lower(),
        func.lower(func.coalesce(DeviceCatalogOption.brand, ""))
        == (brand or "").lower(),
        DeviceCatalogOption.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(DeviceCatalogOption.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError(
            "Ya existe esa opción en el catálogo.",
            409,
            {"name": "Opción duplicada."},
        )


def create_option(db: Session, actor: User, data: dict[str, Any]) -> dict:
    kind = (str(data.get("kind") or "laptop")).strip().lower()
    option_type = validate_choice(
        str(data.get("option_type") or ""),
        OPTION_TYPES,
        "El tipo de opción",
        "option_type",
    )
    name = require_text(data, "name", "El nombre", 2, 120)
    brand = optional_text(data, "brand", "La marca", 80)
    if option_type == "brand":
        brand = None
    elif not brand:
        raise ApiError(
            "El modelo necesita una marca.",
            422,
            {"brand": "Indica la marca del modelo."},
        )
    _assert_unique(
        db, kind=kind, option_type=option_type, brand=brand, name=name
    )
    option = DeviceCatalogOption(
        kind=kind,
        option_type=option_type,
        brand=brand,
        name=name,
        is_active=parse_bool(data.get("is_active"), True),
    )
    db.add(option)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_device_catalog_option",
        entity_type="device_catalog_option",
        entity_id=option.id,
        details={"kind": kind, "option_type": option_type, "name": name, "brand": brand},
    )
    return serialize_option(option)


def get_option(db: Session, option_id: int) -> DeviceCatalogOption:
    option = db.get(DeviceCatalogOption, option_id)
    if option is None or option.deleted_at is not None:
        raise ApiError("La opción del catálogo no existe.", 404)
    return option


def update_option(
    db: Session, actor: User, option_id: int, data: dict[str, Any]
) -> dict:
    option = get_option(db, option_id)
    name = option.name
    brand = option.brand
    if "name" in data:
        name = require_text(data, "name", "El nombre", 2, 120)
    if "brand" in data:
        brand = optional_text(data, "brand", "La marca", 80)
    if option.option_type == "brand":
        brand = None
    elif not brand:
        raise ApiError(
            "El modelo necesita una marca.",
            422,
            {"brand": "Indica la marca del modelo."},
        )
    _assert_unique(
        db,
        kind=option.kind,
        option_type=option.option_type,
        brand=brand,
        name=name,
        exclude_id=option.id,
    )
    option.name = name
    option.brand = brand
    if "is_active" in data:
        option.is_active = parse_bool(data.get("is_active"), option.is_active)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="update_device_catalog_option",
        entity_type="device_catalog_option",
        entity_id=option.id,
        details={"name": name, "brand": brand, "is_active": option.is_active},
    )
    return serialize_option(option)


def delete_option(db: Session, actor: User, option_id: int) -> None:
    option = get_option(db, option_id)
    option.is_active = False
    option.deleted_at = _now()
    db.flush()
    log_audit(
        db,
        user=actor,
        action="delete_device_catalog_option",
        entity_type="device_catalog_option",
        entity_id=option.id,
        details={"name": option.name, "brand": option.brand},
    )
