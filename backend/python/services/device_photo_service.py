"""Fotos obligatorias de equipos.

Al ingresar un equipo (inventario manual, compra de usado o retoma en venta)
se marca ``photos_requested_at``. Queda pendiente hasta tener MIN_PHOTOS fotos
tomadas después de esa fecha. Las fotos se suben desde el celular.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from models import Device, DevicePhoto, Store, User
from utils import photo_storage
from utils.audit import log_audit
from utils.errors import ApiError
from utils.permissions import resolve_store_filter

MIN_PHOTOS = 2
MAX_PHOTOS = 4
MAX_BYTES = 7 * 1024 * 1024

_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def request_photos(device: Device) -> None:
    """Marca el equipo para que le suban fotos nuevas."""
    device.photos_requested_at = _now()


def _detect_type(data: bytes) -> tuple[str, str]:
    for signature, content_type, extension in _SIGNATURES:
        if data.startswith(signature):
            return content_type, extension
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise ApiError(
        "El archivo no es una foto válida. Usa JPG, PNG o WebP.",
        422,
        {"photo": "Formato no soportado."},
    )


def _valid_count_subquery():
    """Fotos vigentes tomadas desde que se pidieron, por equipo."""
    return (
        select(func.count(DevicePhoto.id))
        .where(
            DevicePhoto.device_id == Device.id,
            DevicePhoto.deleted_at.is_(None),
            or_(
                Device.photos_requested_at.is_(None),
                DevicePhoto.created_at >= Device.photos_requested_at,
            ),
        )
        .correlate(Device)
        .scalar_subquery()
    )


def _cover_subquery():
    return (
        select(DevicePhoto.url)
        .where(DevicePhoto.device_id == Device.id, DevicePhoto.deleted_at.is_(None))
        .order_by(DevicePhoto.created_at.desc())
        .limit(1)
        .correlate(Device)
        .scalar_subquery()
    )


def _pending_filter(valid_count):
    return and_(
        Device.photos_requested_at.is_not(None),
        Device.status != "vendido",
        valid_count < MIN_PHOTOS,
    )


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _device_row(device: Device, store_name: Optional[str], valid_count: int, cover: Optional[str]) -> dict:
    required = device.photos_requested_at is not None
    return {
        "id": device.id,
        "imei": device.imei,
        "brand": device.brand,
        "model": device.model,
        "color": device.color,
        "memory_gb": device.memory_gb,
        "storage_gb": device.storage_gb,
        "condition": device.condition,
        "status": device.status,
        "store_id": device.store_id,
        "store_name": store_name,
        "photos_required": required,
        "photos_requested_at": _iso(device.photos_requested_at),
        "photo_count": int(valid_count or 0),
        "min_photos": MIN_PHOTOS,
        "max_photos": MAX_PHOTOS,
        "pending": required and device.status != "vendido" and int(valid_count or 0) < MIN_PHOTOS,
        "cover_url": cover,
        "created_at": _iso(device.created_at),
    }


def list_devices(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> dict:
    scope = resolve_store_filter(actor, store_id)
    valid_count = _valid_count_subquery()
    stmt = (
        select(Device, Store.name, valid_count.label("valid_count"), _cover_subquery().label("cover"))
        .join(Store, Store.id == Device.store_id)
        .where(Device.deleted_at.is_(None))
    )
    if scope is not None:
        stmt = stmt.where(Device.store_id == scope)

    term = (search or "").strip()
    if term:
        like = f"%{term}%"
        stmt = stmt.where(
            or_(
                Device.imei.ilike(like),
                Device.brand.ilike(like),
                Device.model.ilike(like),
                Device.sku.ilike(like),
                Device.serial_number.ilike(like),
            )
        ).order_by(Device.created_at.desc())
    elif status == "completos":
        stmt = stmt.where(
            Device.photos_requested_at.is_not(None), valid_count >= MIN_PHOTOS
        ).order_by(Device.photos_requested_at.desc())
    else:
        stmt = stmt.where(_pending_filter(valid_count)).order_by(Device.photos_requested_at.asc())

    rows = db.execute(stmt.limit(limit)).all()
    return {
        "min_photos": MIN_PHOTOS,
        "pending_count": pending_count(db, actor, store_id=store_id),
        "devices": [_device_row(device, name, count, cover) for device, name, count, cover in rows],
    }


def pending_count(db: Session, actor: User, *, store_id: Optional[int] = None) -> int:
    scope = resolve_store_filter(actor, store_id)
    valid_count = _valid_count_subquery()
    stmt = select(func.count(Device.id)).where(
        Device.deleted_at.is_(None), _pending_filter(valid_count)
    )
    if scope is not None:
        stmt = stmt.where(Device.store_id == scope)
    return int(db.execute(stmt).scalar_one() or 0)


def _load_device(db: Session, actor: User, device_id: int) -> Device:
    device = db.get(Device, device_id)
    if device is None or device.deleted_at is not None:
        raise ApiError("El equipo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este equipo.", 403)
    return device


def get_device(db: Session, actor: User, device_id: int) -> dict:
    device = _load_device(db, actor, device_id)
    store = db.get(Store, device.store_id)
    photos = db.execute(
        select(DevicePhoto, User.full_name)
        .outerjoin(User, User.id == DevicePhoto.uploaded_by)
        .where(DevicePhoto.device_id == device.id, DevicePhoto.deleted_at.is_(None))
        .order_by(DevicePhoto.created_at.asc())
    ).all()
    requested = device.photos_requested_at
    items = []
    valid = 0
    for photo, uploader in photos:
        counts = requested is None or photo.created_at >= requested
        valid += 1 if counts else 0
        items.append(
            {
                "id": photo.id,
                "url": photo.url,
                "content_type": photo.content_type,
                "size_bytes": photo.size_bytes,
                "uploaded_by": uploader,
                "created_at": _iso(photo.created_at),
                "current": counts,
            }
        )
    cover = items[-1]["url"] if items else None
    return _device_row(device, store.name if store else None, valid, cover) | {"photos": items}


def upload_photo(db: Session, actor: User, device_id: int, data: bytes) -> dict:
    device = _load_device(db, actor, device_id)
    if not data:
        raise ApiError("Selecciona una foto.", 422, {"photo": "Foto obligatoria."})
    if len(data) > MAX_BYTES:
        raise ApiError("La foto pesa demasiado (máximo 7 MB).", 413)
    content_type, extension = _detect_type(data)

    current_filter = [DevicePhoto.device_id == device.id, DevicePhoto.deleted_at.is_(None)]
    if device.photos_requested_at is not None:
        # Las fotos de un ingreso anterior no cuentan para el máximo.
        current_filter.append(DevicePhoto.created_at >= device.photos_requested_at)
    current = db.execute(select(func.count(DevicePhoto.id)).where(*current_filter)).scalar_one()
    if int(current or 0) >= MAX_PHOTOS:
        raise ApiError(
            f"Cada equipo admite máximo {MAX_PHOTOS} fotos. Borra una antes de subir otra.", 422
        )

    key = f"equipos/{device.id}/{uuid.uuid4().hex}.{extension}"
    url = photo_storage.save(key, data, content_type)
    photo = DevicePhoto(
        device_id=device.id,
        store_id=device.store_id,
        object_key=key,
        url=url,
        content_type=content_type,
        size_bytes=len(data),
        uploaded_by=actor.id,
    )
    db.add(photo)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="upload_device_photo",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={"photo_id": photo.id, "size_bytes": len(data)},
    )
    return get_device(db, actor, device.id)


def delete_photo(db: Session, actor: User, photo_id: int) -> dict:
    photo = db.get(DevicePhoto, photo_id)
    if photo is None or photo.deleted_at is not None:
        raise ApiError("La foto no existe.", 404)
    device = _load_device(db, actor, photo.device_id)
    photo.deleted_at = _now()
    db.flush()
    log_audit(
        db,
        user=actor,
        action="delete_device_photo",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={"photo_id": photo.id},
    )
    photo_storage.delete(photo.object_key)
    return get_device(db, actor, device.id)


def local_photo_key_allowed(db: Session, actor: User, key: str) -> bool:
    """Solo para desarrollo local: el usuario puede ver esa foto si ve el equipo."""
    photo = db.execute(
        select(DevicePhoto).where(DevicePhoto.object_key == key, DevicePhoto.deleted_at.is_(None))
    ).scalar_one_or_none()
    if photo is None:
        return False
    return actor.role == "superadministrador" or int(photo.store_id) == int(actor.store_id or 0)

