"""Configuración de etiquetas, candidatos y registro de impresiones."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, object_session

from config import PROJECT_ROOT
from models import CatalogProduct, Device, DeviceEvent, MaintenanceOrder, RepairType, Setting, StockLevel, Store, User
from services.device_identity import serial_label
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import money
from utils.validations import parse_optional_int

LABEL_JSON = PROJECT_ROOT / "json" / "label_sizes.json"


def load_label_config() -> dict:
    """Lee json/label_sizes.json en cada llamada.

    Antes se cacheaba con lru_cache y un proceso Flask ya iniciado seguía
    sirviendo la versión anterior del archivo; por eso los campos nuevos solo
    aparecían en el tamaño que ya los tenía. El archivo es pequeño y se lee
    solo al cargar la página de etiquetas.
    """
    try:
        with LABEL_JSON.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise ApiError(
            "No se encontró la configuración de etiquetas (json/label_sizes.json).",
            500,
        ) from exc
    except json.JSONDecodeError as exc:
        raise ApiError("La configuración de etiquetas no es un JSON válido.", 500) from exc
    if not isinstance(data, dict) or not data.get("sizes"):
        raise ApiError("La configuración de etiquetas está incompleta.", 500)
    return data


def label_sizes() -> list[dict]:
    return load_label_config()["sizes"]


def get_size(size_code: Optional[str]) -> dict:
    code = (size_code or "").strip()
    for size in label_sizes():
        if size["code"] == code:
            return size
    raise ApiError(
        "El tamaño de etiqueta no es válido.",
        422,
        {"size": "Tamaños disponibles: " + ", ".join(item["code"] for item in label_sizes()) + "."},
    )


def _setting_value(db: Session, store_id: Optional[int], key: str) -> Optional[str]:
    stmt = select(Setting).where(Setting.key == key)
    if store_id is None:
        stmt = stmt.where(Setting.store_id.is_(None))
    else:
        stmt = stmt.where(or_(Setting.store_id == store_id, Setting.store_id.is_(None)))
        stmt = stmt.order_by(Setting.store_id.desc().nulls_last())
    value = db.scalars(stmt.limit(1)).first()
    return value.value if value else None


def get_config(db: Session, actor: User, store_id: Optional[int] = None) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    config = load_label_config()
    default_size = _setting_value(db, scope_store, "label_size") or config.get("default") or label_sizes()[0]["code"]
    if not any(size["code"] == default_size for size in label_sizes()):
        default_size = label_sizes()[0]["code"]
    store = db.get(Store, scope_store) if scope_store else None
    return {
        "sizes": label_sizes(),
        "default_size": default_size,
        "barcode": config.get("barcode", {}),
        "currency": _setting_value(db, scope_store, "currency") or "COP",
        "store_id": scope_store,
        "store_name": store.name if store else None,
    }


def _device_label(device: Device, store: Optional[Store], db: Optional[Session] = None) -> dict:
    sess = db or object_session(device)
    repair_type_name = None
    rt_id = getattr(device, "repair_type_id", None)
    if sess is not None:
        if rt_id:
            rt = sess.get(RepairType, rt_id)
            if rt:
                repair_type_name = rt.name
        if not repair_type_name and (device.repair_pending or device.status == "en_servicio"):
            mo = sess.scalars(
                select(MaintenanceOrder)
                .where(MaintenanceOrder.device_id == device.id, MaintenanceOrder.status != "cancelado")
                .order_by(MaintenanceOrder.id.desc())
            ).first()
            if mo and mo.repair_type_id:
                rt = sess.get(RepairType, mo.repair_type_id)
                if rt:
                    repair_type_name = rt.name

    details = []
    if device.color:
        details.append(device.color)
    if device.memory_gb:
        details.append(f"{device.memory_gb} GB")
    return {
        "type": "device",
        "id": device.id,
        "title": f"{device.brand} {device.model}".strip(),
        "brand": device.brand,
        "model": device.model,
        "name": f"{device.brand} {device.model}".strip(),
        "color": device.color,
        "memory_gb": device.memory_gb,
        "battery_percent": device.battery_percent,
        "sim_type": device.sim_type,
        "subtitle": " · ".join(details) or device.condition,
        "imei": device.imei,
        "serial_label": serial_label(device.imei),
        "barcode": device.imei,
        "price": money(device.sale_price),
        "condition": device.condition,
        "status": device.status,
        "repair_pending": bool(device.repair_pending),
        "repair_type_id": rt_id,
        "repair_type_name": repair_type_name,
        "debt_pending": bool(device.debt_pending),
        "store_id": device.store_id,
        "store_name": store.name if store else None,
    }


def _product_label(
    product: CatalogProduct,
    level: Optional[StockLevel],
    store: Store,
) -> dict:
    return {
        "type": "product",
        "id": product.id,
        "title": f"{product.brand or ''} {product.name}".strip(),
        "brand": product.brand,
        "model": product.name,
        "name": product.name,
        "color": None,
        "memory_gb": None,
        "subtitle": product.sku,
        "sku": product.sku,
        "imei": None,
        "barcode": product.barcode,
        "price": money(product.suggested_price),
        "condition": None,
        "status": "en_stock" if level and level.quantity > 0 else "sin_stock",
        "quantity": int(level.quantity) if level else 0,
        "store_id": level.store_id if level else None,
        "store_name": store.name if store else None,
    }


def _order_label(
    order: MaintenanceOrder,
    store: Optional[Store],
    db: Optional[Session] = None,
) -> dict:
    sess = db or object_session(order)
    repair_type_name = None
    if sess is not None and order.repair_type_id:
        rt = sess.get(RepairType, order.repair_type_id)
        if rt:
            repair_type_name = rt.name

    serial_val = order.external_serial or f"ORD-{order.id}"
    brand = order.external_brand or ""
    model = order.external_model or ""
    title = f"{brand} {model}".strip() or "Equipo externo"

    details = []
    if order.external_color:
        details.append(order.external_color)
    if order.customer_name:
        details.append(f"Cli: {order.customer_name}")

    return {
        "type": "order",
        "id": order.id,
        "title": title,
        "brand": brand,
        "model": model,
        "name": title,
        "color": order.external_color,
        "memory_gb": None,
        "battery_percent": None,
        "sim_type": None,
        "subtitle": " · ".join(details) or "Servicio Técnico",
        "imei": serial_val,
        "serial_label": (order.serial_kind or "IMEI").upper(),
        "barcode": serial_val,
        "price": money(order.customer_charge or Decimal("0")),
        "condition": "externo",
        "status": order.status,
        "repair_pending": True,
        "repair_type_id": order.repair_type_id,
        "repair_type_name": repair_type_name,
        "debt_pending": False,
        "store_id": order.store_id,
        "store_name": store.name if store else None,
        "order_id": order.id,
        "customer_name": order.customer_name,
        "customer_phone": order.customer_phone,
        "forceMode": "process",
    }


def list_candidates(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    search: Optional[str] = None,
    kind: str = "device",
    device_id: Optional[int] = None,
    order_id: Optional[int] = None,
    limit: int = 50,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    kind = (kind or "device").strip().lower()
    if kind not in ("device", "product", "process", "all"):
        raise ApiError(
            "El tipo de etiqueta no es válido.",
            422,
            {"kind": "Usa device, product, process o all."},
        )
    capped = max(1, min(limit, 200))
    results: list[dict] = []
    seen_keys: set[str] = set()

    # Si se pide una orden específica por URL (/etiquetas?order=123),
    # garantizar que siempre aparezca de primero en la lista.
    if order_id:
        target_order = db.get(MaintenanceOrder, order_id)
        if target_order and target_order.status != "cancelado":
            if target_order.device_id:
                target = db.get(Device, target_order.device_id)
                if target and target.deleted_at is None:
                    if scope_store is None or target.store_id == scope_store:
                        item = _device_label(target, db.get(Store, target.store_id), db=db)
                        if target_order.repair_type_id:
                            rt = db.get(RepairType, target_order.repair_type_id)
                            if rt:
                                item["repair_type_name"] = rt.name
                        item["order_id"] = target_order.id
                        item["forceMode"] = "process"
                        results.append(item)
                        seen_keys.add(f"device:{target.id}")
            else:
                if scope_store is None or target_order.store_id == scope_store:
                    item = _order_label(target_order, db.get(Store, target_order.store_id), db=db)
                    results.append(item)
                    seen_keys.add(f"order:{target_order.id}")

    # Si se pide un dispositivo específico por URL (/etiquetas?device=123),
    # garantizar que siempre aparezca de primero en la lista.
    if device_id and f"device:{device_id}" not in seen_keys:
        target = db.get(Device, device_id)
        if target and target.deleted_at is None:
            if scope_store is None or target.store_id == scope_store:
                item = _device_label(target, db.get(Store, target.store_id), db=db)
                results.append(item)
                seen_keys.add(f"device:{target.id}")

    if kind == "process":
        process_stmt = select(Device).where(
            Device.deleted_at.is_(None),
            or_(Device.repair_pending.is_(True), Device.status == "en_servicio"),
        )
        if scope_store is not None:
            process_stmt = process_stmt.where(Device.store_id == scope_store)
        if search:
            value = search.strip()
            like = f"%{value.lower()}%"
            process_stmt = process_stmt.where(
                or_(
                    Device.imei.like(f"%{value}%"),
                    func.lower(Device.brand).like(like),
                    func.lower(Device.model).like(like),
                )
            )
        devices = db.scalars(
            process_stmt.order_by(Device.created_at.desc(), Device.id.desc()).limit(capped)
        ).all()
        for device in devices:
            key = f"device:{device.id}"
            if key not in seen_keys:
                results.append(_device_label(device, db.get(Store, device.store_id), db=db))
                seen_keys.add(key)
        if len(results) < capped:
            order_stmt = select(MaintenanceOrder).where(
                MaintenanceOrder.status == "en_servicio",
                MaintenanceOrder.is_external.is_(True),
            )
            if scope_store is not None:
                order_stmt = order_stmt.where(MaintenanceOrder.store_id == scope_store)
            if search:
                value = search.strip()
                like = f"%{value.lower()}%"
                order_stmt = order_stmt.where(
                    or_(
                        MaintenanceOrder.external_serial.like(f"%{value}%"),
                        func.lower(MaintenanceOrder.external_brand).like(like),
                        func.lower(MaintenanceOrder.external_model).like(like),
                        func.lower(MaintenanceOrder.customer_name).like(like),
                    )
                )
            orders = db.scalars(
                order_stmt.order_by(MaintenanceOrder.sent_at.desc(), MaintenanceOrder.id.desc()).limit(
                    capped - len(results)
                )
            ).all()
            for mo in orders:
                key = f"order:{mo.id}"
                if key not in seen_keys:
                    results.append(_order_label(mo, db.get(Store, mo.store_id), db=db))
                    seen_keys.add(key)
        return results[:capped]

    if kind in ("device", "all"):
        device_stmt = select(Device).where(
            Device.deleted_at.is_(None),
            Device.status.in_(("en_stock", "en_servicio")),
        )
        if scope_store is not None:
            device_stmt = device_stmt.where(Device.store_id == scope_store)
        if search:
            value = search.strip()
            like = f"%{value.lower()}%"
            device_stmt = device_stmt.where(
                or_(
                    Device.imei.like(f"%{value}%"),
                    func.lower(Device.brand).like(like),
                    func.lower(Device.model).like(like),
                )
            )
        devices = db.scalars(
            device_stmt.order_by(Device.created_at.desc(), Device.id.desc()).limit(capped)
        ).all()
        for device in devices:
            key = f"device:{device.id}"
            if key not in seen_keys:
                results.append(_device_label(device, db.get(Store, device.store_id)))
                seen_keys.add(key)

    if kind in ("product", "all") and len(results) < capped:
        product_stmt = select(CatalogProduct).where(
            CatalogProduct.deleted_at.is_(None),
            CatalogProduct.is_active.is_(True),
        )
        if search:
            value = search.strip()
            like = f"%{value.lower()}%"
            product_stmt = product_stmt.where(
                or_(
                    func.lower(CatalogProduct.name).like(like),
                    func.lower(func.coalesce(CatalogProduct.brand, "")).like(like),
                    func.lower(CatalogProduct.sku).like(like),
                    CatalogProduct.barcode.like(f"%{value}%"),
                )
            )
        products = db.scalars(
            product_stmt.order_by(CatalogProduct.name).limit(capped)
        ).all()
        for product in products:
            key = f"product:{product.id}"
            if key not in seen_keys:
                level_stmt = select(StockLevel).where(
                    StockLevel.catalog_product_id == product.id
                )
                if scope_store is not None:
                    level_stmt = level_stmt.where(StockLevel.store_id == scope_store)
                level = db.scalars(level_stmt).first()
                store = db.get(Store, level.store_id) if level else None
                results.append(_product_label(product, level, store))
                seen_keys.add(key)

    return results[:capped]


def _device_ids(data: dict[str, Any]) -> list[int]:
    raw = data.get("device_ids")
    if raw is None:
        raw = [data.get("device_id")] if data.get("device_id") not in (None, "") else []
    if not isinstance(raw, list):
        raise ApiError("Los dispositivos deben enviarse como una lista.", 422, {"device_ids": "Lista no válida."})
    ids: list[int] = []
    for value in raw:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ApiError("Los identificadores de dispositivo no son válidos.", 422) from exc
        if number not in ids:
            ids.append(number)
    return ids


def _product_ids(data: dict[str, Any]) -> list[int]:
    raw = data.get("product_ids") or []
    if not isinstance(raw, list):
        raise ApiError("Los productos deben enviarse como una lista.", 422, {"product_ids": "Lista no válida."})
    ids: list[int] = []
    for value in raw:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ApiError("Los identificadores de producto no son válidos.", 422) from exc
        if number not in ids:
            ids.append(number)
    return ids


def _order_ids(data: dict[str, Any]) -> list[int]:
    raw = data.get("order_ids")
    if raw is None:
        raw = [data.get("order_id")] if data.get("order_id") not in (None, "") else []
    if not isinstance(raw, list):
        return []
    ids: list[int] = []
    for value in raw:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number not in ids:
            ids.append(number)
    return ids


def log_print(db: Session, actor: User, data: dict[str, Any]) -> dict:
    size = get_size(str(data.get("size", "")))
    copies = parse_optional_int(data.get("copies"), "copies", 1, 100) or 1
    device_ids = _device_ids(data)
    product_ids = _product_ids(data)
    order_ids = _order_ids(data)
    if not device_ids and not product_ids and not order_ids:
        raise ApiError(
            "Selecciona al menos una etiqueta para imprimir.",
            422,
            {"device_ids": "Sin etiquetas seleccionadas."},
        )

    stores: set[int] = set()
    devices = []
    for device_id in device_ids:
        device = db.get(Device, device_id)
        if device is None or device.deleted_at is not None:
            raise ApiError(f"El dispositivo {device_id} no existe.", 404)
        if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
            raise ApiError("No tienes acceso a este dispositivo.", 403)
        stores.add(int(device.store_id))
        devices.append(device)

    for product_id in product_ids:
        product = db.get(CatalogProduct, product_id)
        if product is None or product.deleted_at is not None:
            raise ApiError(f"El producto {product_id} no existe.", 404)

    for order_id in order_ids:
        order = db.get(MaintenanceOrder, order_id)
        if order is None:
            raise ApiError(f"La orden {order_id} no existe.", 404)
        if actor.role != "superadministrador" and int(order.store_id) != int(actor.store_id or 0):
            raise ApiError("No tienes acceso a esta orden.", 403)
        stores.add(int(order.store_id))

    for device in devices:
        db.add(
            DeviceEvent(
                device_id=device.id,
                store_id=device.store_id,
                user_id=actor.id,
                event_type="etiqueta",
                description=f"Etiqueta impresa ({size['code']}, {copies} copia{'s' if copies != 1 else ''})",
                event_metadata={
                    "size": size["code"],
                    "copies": copies,
                    "barcode": device.imei,
                },
            )
        )

    log_audit(
        db,
        user=actor,
        action="print_labels",
        entity_type="label",
        store_id=next(iter(stores)) if len(stores) == 1 else None,
        details={
            "size": size["code"],
            "copies": copies,
            "device_ids": device_ids,
            "product_ids": product_ids,
            "order_ids": order_ids,
        },
    )
    return {
        "size": size["code"],
        "copies": copies,
        "device_count": len(device_ids),
        "product_count": len(product_ids),
        "order_count": len(order_ids),
        "label_count": (len(device_ids) + len(product_ids) + len(order_ids)) * copies,
        "device_ids": device_ids,
        "product_ids": product_ids,
        "order_ids": order_ids,
    }
