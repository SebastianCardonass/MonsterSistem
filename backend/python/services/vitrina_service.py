"""Vitrina pública: enlaces secretos por tienda para mostrar equipos a clientes.

Solo se publican equipos en stock, sin reparación pendiente y con al menos una
foto vigente. Nunca se exponen el IMEI, el costo ni datos de proveedores.
"""

from __future__ import annotations

import io
import re
import secrets
import zipfile
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from models import Category, Device, DevicePhoto, Store, User, VitrinaLink
from services.store_service import resolve_store_for_actor
from utils import photo_storage
from utils.audit import log_audit
from utils.errors import ApiError
from utils.permissions import resolve_store_filter

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,64}$")
_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _require_admin(actor: User) -> None:
    if actor.role not in ("superadministrador", "administrador"):
        raise ApiError("Solo los administradores pueden manejar los enlaces de la vitrina.", 403)


def _link_payload(link: VitrinaLink, store_name: Optional[str], creator: Optional[str]) -> dict:
    return {
        "id": link.id,
        "store_id": link.store_id,
        "store_name": store_name,
        "label": link.label,
        "path": f"/vitrina/{link.token}",
        "created_by": creator,
        "created_at": _iso(link.created_at),
        "last_viewed_at": _iso(link.last_viewed_at),
        "view_count": int(link.view_count or 0),
        "active": link.revoked_at is None,
    }


# ---------------------------------------------------------------------------
# Administración de enlaces
# ---------------------------------------------------------------------------
def list_links(db: Session, actor: User, *, store_id: Optional[int] = None) -> list[dict]:
    _require_admin(actor)
    scope = resolve_store_filter(actor, store_id)
    stmt = (
        select(VitrinaLink, Store.name, User.full_name)
        .join(Store, Store.id == VitrinaLink.store_id)
        .outerjoin(User, User.id == VitrinaLink.created_by)
        .where(VitrinaLink.revoked_at.is_(None))
        .order_by(VitrinaLink.created_at.desc())
    )
    if scope is not None:
        stmt = stmt.where(VitrinaLink.store_id == scope)
    return [_link_payload(link, name, creator) for link, name, creator in db.execute(stmt).all()]


def create_link(db: Session, actor: User, data: dict[str, Any]) -> dict:
    _require_admin(actor)
    store_id = resolve_store_for_actor(db, actor, data.get("store_id"), required=True, active=True)
    label = str(data.get("label") or "").strip()[:80] or None
    link = VitrinaLink(
        store_id=store_id,
        token=secrets.token_urlsafe(32),
        label=label,
        created_by=actor.id,
    )
    db.add(link)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_vitrina_link",
        entity_type="vitrina_link",
        entity_id=link.id,
        store_id=store_id,
        details={"label": label},
    )
    store = db.get(Store, store_id)
    return _link_payload(link, store.name if store else None, actor.full_name)


def revoke_link(db: Session, actor: User, link_id: int) -> dict:
    _require_admin(actor)
    link = db.get(VitrinaLink, link_id)
    if link is None or link.revoked_at is not None:
        raise ApiError("El enlace no existe o ya estaba desactivado.", 404)
    if actor.role != "superadministrador" and int(link.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este enlace.", 403)
    link.revoked_at = _now()
    db.flush()
    log_audit(
        db,
        user=actor,
        action="revoke_vitrina_link",
        entity_type="vitrina_link",
        entity_id=link.id,
        store_id=link.store_id,
    )
    return {"id": link.id, "active": False}


# ---------------------------------------------------------------------------
# Vitrina pública (sin sesión)
# ---------------------------------------------------------------------------
def _active_link(db: Session, token: str) -> tuple[VitrinaLink, Store]:
    if not token or not _TOKEN_RE.match(token):
        raise ApiError("Este enlace no existe o ya no está disponible.", 404)
    row = db.execute(
        select(VitrinaLink, Store)
        .join(Store, Store.id == VitrinaLink.store_id)
        .where(
            VitrinaLink.token == token,
            VitrinaLink.revoked_at.is_(None),
            Store.deleted_at.is_(None),
            Store.is_active.is_(True),
        )
    ).first()
    if row is None:
        raise ApiError("Este enlace no existe o ya no está disponible.", 404)
    return row[0], row[1]


def _visible_devices_stmt(store_id: int):
    return (
        select(Device, Category.name, Category.has_battery)
        .join(Category, Category.id == Device.category_id)
        .where(
            Device.store_id == store_id,
            Device.deleted_at.is_(None),
            Device.status == "en_stock",
            Device.repair_pending.is_(False),
        )
    )


def _current_photo_filter():
    return (
        DevicePhoto.deleted_at.is_(None),
        or_(
            Device.photos_requested_at.is_(None),
            DevicePhoto.created_at >= Device.photos_requested_at,
        ),
    )


def public_catalog(db: Session, token: str) -> dict:
    link, store = _active_link(db, token)
    devices = db.execute(
        _visible_devices_stmt(store.id).order_by(Device.brand.asc(), Device.model.asc(), Device.id.asc())
    ).all()
    device_ids = [row[0].id for row in devices]
    photos_by_device: dict[int, list[dict]] = {}
    if device_ids:
        rows = db.execute(
            select(DevicePhoto)
            .join(Device, Device.id == DevicePhoto.device_id)
            .where(DevicePhoto.device_id.in_(device_ids), *_current_photo_filter())
            .order_by(DevicePhoto.created_at.asc())
        ).scalars()
        for photo in rows:
            url = photo.url
            if not url.startswith(("https://", "http://")):
                # Foto guardada en el servidor (antes de R2): /media exige sesión,
                # así que el cliente la ve a través del enlace de la vitrina.
                url = f"/api/vitrina/public/{token}/photos/{photo.id}/view"
            photos_by_device.setdefault(photo.device_id, []).append({"id": photo.id, "url": url})

    items = []
    for device, category_name, has_battery in devices:
        photos = photos_by_device.get(device.id)
        if not photos:
            continue
        items.append(
            {
                "id": device.id,
                "category": category_name,
                "brand": device.brand,
                "model": device.model,
                "color": device.color,
                "condition": device.condition,
                "memory_gb": device.memory_gb,
                "storage_gb": device.storage_gb,
                "ram_gb": device.ram_gb,
                "battery_percent": device.battery_percent,
                "has_battery": bool(has_battery),
                "sim_type": device.sim_type,
                "screen_inches": float(device.screen_inches) if device.screen_inches is not None else None,
                "processor": device.processor,
                "sale_price": float(device.sale_price or 0),
                "photos": photos,
            }
        )

    db.execute(
        update(VitrinaLink)
        .where(VitrinaLink.id == link.id)
        .values(view_count=VitrinaLink.view_count + 1, last_viewed_at=_now())
    )
    return {
        "store": {
            "name": store.name,
            "address": store.address,
            "phone": store.phone,
        },
        "label": link.label,
        "generated_at": _now().isoformat(),
        "devices": items,
    }


def _slug(text: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "-", text or "").strip("-").lower()
    return value[:60] or "equipo"


def _device_for_download(db: Session, token: str, device_id: int) -> tuple[Device, Store]:
    _, store = _active_link(db, token)
    row = db.execute(_visible_devices_stmt(store.id).where(Device.id == device_id)).first()
    if row is None:
        raise ApiError("Ese equipo ya no está disponible.", 404)
    return row[0], store


def download_photo(db: Session, token: str, photo_id: int) -> tuple[bytes, str, str]:
    _, store = _active_link(db, token)
    row = db.execute(
        select(DevicePhoto, Device)
        .join(Device, Device.id == DevicePhoto.device_id)
        .where(
            DevicePhoto.id == photo_id,
            Device.store_id == store.id,
            Device.deleted_at.is_(None),
            Device.status == "en_stock",
            Device.repair_pending.is_(False),
            *_current_photo_filter(),
        )
    ).first()
    if row is None:
        raise ApiError("Esa foto ya no está disponible.", 404)
    photo, device = row
    data = photo_storage.read(photo.object_key, photo.url)
    extension = _EXTENSIONS.get(photo.content_type, "jpg")
    filename = f"{_slug(device.brand + ' ' + device.model)}-{photo.id}.{extension}"
    return data, photo.content_type, filename


def download_device_zip(db: Session, token: str, device_id: int) -> tuple[bytes, str]:
    device, _ = _device_for_download(db, token, device_id)
    photos = db.execute(
        select(DevicePhoto)
        .join(Device, Device.id == DevicePhoto.device_id)
        .where(DevicePhoto.device_id == device.id, *_current_photo_filter())
        .order_by(DevicePhoto.created_at.asc())
    ).scalars().all()
    if not photos:
        raise ApiError("Este equipo no tiene fotos.", 404)
    name = _slug(device.brand + " " + device.model)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for index, photo in enumerate(photos, start=1):
            extension = _EXTENSIONS.get(photo.content_type, "jpg")
            archive.writestr(f"{name}-{index}.{extension}", photo_storage.read(photo.object_key, photo.url))
    return buffer.getvalue(), f"{name}-fotos.zip"
