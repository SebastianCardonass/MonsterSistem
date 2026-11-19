"""Preferencias de dispositivos por usuario.

Cada usuario puede guardar una impresora térmica, una impresora de etiquetas y
un escáner. La selección es personal (no de tienda) porque depende del equipo
físico conectado al navegador de cada persona.

El backend solo guarda la identidad y el estado de la selección; la detección
real (WebUSB, Web Serial, Web Bluetooth o teclado) ocurre en el navegador.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import User, UserDevice
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import serialize_user_device
from utils.validations import (
    optional_text,
    parse_bool,
    parse_optional_int,
    require_text,
    validate_choice,
)

DEVICE_TYPES = ("thermal_printer", "label_printer", "scanner")
CONNECTION_TYPES = ("usb", "serial", "bluetooth", "system", "keyboard", "hid", "manual")

DEVICE_LABELS = {
    "thermal_printer": "Impresora térmica",
    "label_printer": "Impresora de etiquetas",
    "scanner": "Escáner de códigos",
}

MAX_METADATA_KEYS = 30


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_device_type(device_type: str) -> str:
    return validate_choice(
        device_type,
        DEVICE_TYPES,
        "El tipo de dispositivo",
        "device_type",
    )


def _row(db: Session, user_id: int, device_type: str) -> Optional[UserDevice]:
    return db.scalars(
        select(UserDevice).where(
            UserDevice.user_id == user_id,
            UserDevice.device_type == device_type,
        )
    ).first()


def _clean_metadata(value: Any) -> dict:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise ApiError(
            "Los datos adicionales del dispositivo no son válidos.",
            422,
            {"metadata": "Debe ser un objeto JSON."},
        )
    if len(value) > MAX_METADATA_KEYS:
        raise ApiError(
            "Los datos adicionales del dispositivo son demasiado grandes.",
            422,
            {"metadata": f"Máximo {MAX_METADATA_KEYS} campos."},
        )
    clean: dict[str, Any] = {}
    for key, item in value.items():
        name = str(key).strip()[:60]
        if not name:
            continue
        if isinstance(item, (str, int, float, bool)) or item is None:
            clean[name] = str(item)[:300] if isinstance(item, str) else item
        else:
            clean[name] = str(item)[:300]
    return clean


def get_user_devices(db: Session, actor: User) -> dict:
    rows = db.scalars(
        select(UserDevice)
        .where(UserDevice.user_id == actor.id)
        .order_by(UserDevice.device_type)
    ).all()
    by_type: dict[str, Optional[dict]] = {device_type: None for device_type in DEVICE_TYPES}
    for row in rows:
        if row.device_type in by_type:
            by_type[row.device_type] = serialize_user_device(row)
    return {
        "devices": by_type,
        "device_types": [
            {"code": device_type, "label": DEVICE_LABELS[device_type]}
            for device_type in DEVICE_TYPES
        ],
    }


def upsert_user_device(
    db: Session,
    actor: User,
    device_type: str,
    data: dict[str, Any],
) -> dict:
    device_type = _validate_device_type(device_type)
    display_name = require_text(
        data,
        "display_name",
        "El nombre del dispositivo",
        1,
        120,
    )
    connection_type = validate_choice(
        str(data.get("connection_type", "")),
        CONNECTION_TYPES,
        "El tipo de conexión",
        "connection_type",
    )
    device_key = optional_text(data, "device_key", "La clave del dispositivo", 200)
    if not device_key:
        device_key = f"{connection_type}:{display_name}"[:200]

    vendor_id = parse_optional_int(data.get("vendor_id"), "vendor_id", 0, 65535)
    product_id = parse_optional_int(data.get("product_id"), "product_id", 0, 65535)
    serial_number = optional_text(data, "serial_number", "El número de serie", 120)
    metadata = _clean_metadata(data.get("metadata"))
    connected = parse_bool(data.get("connected"), False)
    tested = parse_bool(data.get("tested"), False)

    row = _row(db, actor.id, device_type)
    if row is None:
        row = UserDevice(
            user_id=actor.id,
            device_type=device_type,
            display_name=display_name,
            connection_type=connection_type,
            device_key=device_key,
            vendor_id=vendor_id,
            product_id=product_id,
            serial_number=serial_number,
            device_metadata=metadata,
        )
        db.add(row)
    else:
        row.display_name = display_name
        row.connection_type = connection_type
        row.device_key = device_key
        row.vendor_id = vendor_id
        row.product_id = product_id
        row.serial_number = serial_number
        row.device_metadata = metadata

    now = _now()
    if connected:
        row.last_connected_at = now
    if tested:
        row.last_tested_at = now

    db.flush()
    log_audit(
        db,
        user=actor,
        action="update_user_device",
        entity_type="user_device",
        entity_id=row.id,
        store_id=actor.store_id,
        details={
            "device_type": device_type,
            "display_name": display_name,
            "connection_type": connection_type,
            "connected": connected,
            "tested": tested,
        },
    )
    db.flush()
    return serialize_user_device(row)


def mark_user_device_tested(
    db: Session,
    actor: User,
    device_type: str,
    data: dict[str, Any],
) -> dict:
    device_type = _validate_device_type(device_type)
    row = _row(db, actor.id, device_type)
    if row is None:
        raise ApiError(
            "No hay un dispositivo guardado de ese tipo.",
            404,
            {"device_type": device_type},
        )

    connected = parse_bool(data.get("connected"), False)
    now = _now()
    row.last_tested_at = now
    if connected:
        row.last_connected_at = now

    metadata = _clean_metadata(data.get("metadata"))
    if metadata:
        merged = dict(row.device_metadata or {})
        merged.update(metadata)
        row.device_metadata = merged

    db.flush()
    log_audit(
        db,
        user=actor,
        action="test_user_device",
        entity_type="user_device",
        entity_id=row.id,
        store_id=actor.store_id,
        details={
            "device_type": device_type,
            "connected": connected,
            "metadata": metadata,
        },
    )
    db.flush()
    return serialize_user_device(row)


def delete_user_device(db: Session, actor: User, device_type: str) -> dict:
    device_type = _validate_device_type(device_type)
    row = _row(db, actor.id, device_type)
    if row is None:
        raise ApiError(
            "No hay un dispositivo guardado de ese tipo.",
            404,
            {"device_type": device_type},
        )

    db.delete(row)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="delete_user_device",
        entity_type="user_device",
        entity_id=row.id,
        store_id=actor.store_id,
        details={"device_type": device_type},
    )
    db.flush()
    return {"device_type": device_type, "removed": True}
