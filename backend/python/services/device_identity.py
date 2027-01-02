"""Identidad de equipos: IMEI real o código interno para tablets y relojes."""

from __future__ import annotations

import re
from datetime import datetime, timezone
import unicodedata
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Category, Device, DeviceEvent, User
from utils.audit import log_audit
from utils.errors import ApiError
from utils.validations import validate_imei

PREFIX_BY_KIND = {"tablet": "TAB", "watch": "REL", "laptop": "LAP"}
GENERATED_RE = re.compile(r"^(TAB|REL|LAP)-(\d{1,9})$")


def _normalize(text: Optional[str]) -> str:
    value = unicodedata.normalize("NFD", str(text or ""))
    return "".join(char for char in value if not unicodedata.combining(char)).strip().lower()


def category_kind(category: Optional[Category]) -> Optional[str]:
    text = _normalize(category.name if category is not None else "")
    if not text:
        return None
    if "tablet" in text or "ipad" in text or "pad" in text or re.search(r"\btab\b", text):
        return "tablet"
    if "reloj" in text or "watch" in text:
        return "watch"
    if (
        "portatil" in text
        or "laptop" in text
        or "macbook" in text
        or "notebook" in text
    ):
        return "laptop"
    if "telefono" in text or "celular" in text or "smartphone" in text or "phone" in text:
        return "phone"
    return None


def allows_generated_serial(category: Optional[Category]) -> bool:
    return category_kind(category) in PREFIX_BY_KIND


def normalize_generated_serial(value: str) -> Optional[str]:
    match = GENERATED_RE.match(str(value or "").strip().upper())
    if not match:
        return None
    prefix, digits = match.groups()
    return f"{prefix}-{int(digits):06d}"


def is_generated_serial(value: Optional[str]) -> bool:
    return normalize_generated_serial(str(value or "")) is not None


def serial_label(value: Optional[str]) -> str:
    return "Código" if is_generated_serial(value) else "IMEI"


def _next_generated_serial(
    db: Session,
    prefix: str,
    reserved: Iterable[str] = (),
) -> str:
    reserved_values = {str(item).strip().upper() for item in reserved if item}
    used = db.scalars(select(Device.imei).where(Device.imei.like(f"{prefix}-%"))).all()
    highest = 0
    for value in used:
        normalized = normalize_generated_serial(str(value or ""))
        if not normalized:
            continue
        highest = max(highest, int(normalized.split("-", 1)[1]))
    number = highest + 1
    while True:
        candidate = f"{prefix}-{number:06d}"
        exists = db.execute(
            select(Device.id).where(Device.imei == candidate).limit(1)
        ).scalar_one_or_none()
        if exists is None and candidate not in reserved_values:
            return candidate
        number += 1


def resolve_serial(
    db: Session,
    category: Category,
    raw_value: object,
    *,
    reserved: Iterable[str] = (),
) -> str:
    """Devuelve un IMEI validado o genera el código interno de la categoría."""
    value = re.sub(r"\s+", "", str(raw_value or ""))
    kind = category_kind(category)
    if kind == "laptop":
        # Los portátiles se identifican con un código interno LAP-; el serial
        # real del fabricante se guarda aparte en devices.serial_number.
        generated = normalize_generated_serial(value)
        if generated is not None:
            return generated
        return _next_generated_serial(db, "LAP", reserved)
    if value:
        generated = normalize_generated_serial(value)
        if generated is not None:
            return generated
        return validate_imei(value)
    if not allows_generated_serial(category):
        raise ApiError(
            "El IMEI es obligatorio para esta categoría.",
            422,
            {"imei": "Escribe un IMEI de 15 dígitos."},
        )
    return _next_generated_serial(db, PREFIX_BY_KIND[category_kind(category)], reserved)


def find_device_by_serial(db: Session, serial: str) -> Optional[Device]:
    return db.scalars(
        select(Device)
        .where(Device.imei == serial, Device.deleted_at.is_(None))
        .limit(1)
    ).first()


def assert_reactivable(actor: User, device: Device, store_id: int) -> None:
    if device.status != "vendido":
        raise ApiError(
            f"Ya existe un dispositivo con ese {serial_label(device.imei).lower()}.",
            409,
            {"imei": f"El equipo está registrado en estado «{device.status}»."},
        )
    if actor.role != "superadministrador" and int(device.store_id) != int(store_id):
        raise ApiError(
            "Ese equipo está registrado en otra tienda.",
            409,
            {"imei": "Pide a un superadministrador que lo transfiera."},
        )


def reactivate_device(
    db: Session,
    actor: User,
    device: Device,
    *,
    store_id: int,
    fields: dict,
    source: str,
    person_id: Optional[int] = None,
    purchase_id: Optional[int] = None,
    description: str = "",
) -> int:
    """Reingresa un equipo vendido conservando su historial. Devuelve la tienda anterior."""
    previous_store_id = int(device.store_id)
    for key, value in fields.items():
        setattr(device, key, value)
    # Es una compra nueva: los arreglos del ingreso anterior ya no cuentan.
    device.repair_cost = 0
    device.cost_pending = bool(fields.get("cost_pending", False))
    device.store_id = store_id
    device.status = "en_stock"
    device.photos_requested_at = datetime.now(timezone.utc)
    metadata = {
        "reentry": True,
        "previous_status": "vendido",
        "previous_store_id": previous_store_id,
    }
    if purchase_id is not None:
        metadata["purchase_id"] = purchase_id
    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=store_id,
            user_id=actor.id,
            person_id=person_id,
            event_type="reingreso",
            description=description or "Reingreso al inventario de un equipo vendido",
            purchase_id=purchase_id,
            event_metadata=metadata,
        )
    )
    log_audit(
        db,
        user=actor,
        action="reenter_device",
        entity_type="device",
        entity_id=device.id,
        store_id=store_id,
        details={
            "imei": device.imei,
            "source": source,
            "previous_store_id": previous_store_id,
        },
    )
    return previous_store_id
