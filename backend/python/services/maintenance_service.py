"""Mantenimientos, técnicos y tipos de reparación."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import Date, case, func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import (
    CashMovement,
    Category,
    Device,
    DeviceEvent,
    MaintenanceOrder,
    RepairType,
    Store,
    Technician,
    User,
    WarrantyClaim,
)
from services import cash_service, code_service
from services.device_identity import allows_generated_serial, resolve_serial
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import (
    serialize_device,
    serialize_maintenance_order,
    serialize_repair_type,
    serialize_technician,
)
from utils.validations import (
    optional_text,
    parse_bool,
    require_int,
    require_text,
    to_money,
    validate_choice,
    validate_imei,
    validate_phone,
)

MAINTENANCE_STATUSES = ("en_servicio", "devuelto", "cancelado")
COST_SOURCES = ("plante", "caja")


# ---------------------------------------------------------------------------
# Utilidades internas
# ---------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _business_date(db: Session, store: Store) -> date:
    return db.execute(
        select(func.timezone(store.timezone or Config.STORE_TIMEZONE, func.now()).cast(Date))
    ).scalar_one()


def _parse_hours(value: Any, label: str, *, maximum: float = 8760) -> Decimal:
    if value in (None, ""):
        raise ApiError(f"{label} es obligatorio.", 422, {"estimated_hours": "Valor obligatorio."})
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ApiError(
            f"{label} debe ser un valor numérico.",
            422,
            {"estimated_hours": "Valor no válido."},
        ) from exc
    number = number.quantize(Decimal("0.01"))
    if number <= 0:
        raise ApiError(
            f"{label} debe ser mayor que cero.",
            422,
            {"estimated_hours": "Mínimo 0.01 horas."},
        )
    if number > Decimal(str(maximum)):
        raise ApiError(
            f"{label} no puede superar {maximum:g} horas.",
            422,
            {"estimated_hours": f"Máximo {maximum:g} horas."},
        )
    return number


def _parse_local_datetime(value: Any, store: Store, field: str, label: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ApiError(f"{label} es obligatoria.", 422, {field: "Valor obligatorio."})
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ApiError(
            f"{label} no es válida.",
            422,
            {field: "Usa el formato AAAA-MM-DD HH:MM."},
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(store.timezone or Config.STORE_TIMEZONE))
    return parsed.astimezone(timezone.utc)


def _get_order(db: Session, order_id: int, *, lock: bool = False) -> MaintenanceOrder:
    stmt = select(MaintenanceOrder).where(MaintenanceOrder.id == order_id)
    if lock:
        stmt = stmt.with_for_update()
    order = db.scalars(stmt).first()
    if order is None:
        raise ApiError("La orden de mantenimiento no existe.", 404)
    return order


def _assert_order_access(actor: User, order: MaintenanceOrder) -> None:
    if actor.role != "superadministrador" and int(order.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a esta orden de mantenimiento.", 403)


def _get_technician(db: Session, technician_id: int, *, store_id: Optional[int] = None) -> Technician:
    technician = db.get(Technician, technician_id)
    if technician is None or technician.deleted_at is not None:
        raise ApiError("El técnico no existe.", 404)
    if store_id is not None and int(technician.store_id) != int(store_id):
        raise ApiError("El técnico no pertenece a la tienda seleccionada.", 422, {"technician_id": "Técnico de otra tienda."})
    return technician


def _get_repair_type(db: Session, repair_type_id: int) -> RepairType:
    repair_type = db.get(RepairType, repair_type_id)
    if repair_type is None or repair_type.deleted_at is not None:
        raise ApiError("El tipo de reparación no existe.", 404)
    return repair_type


# ---------------------------------------------------------------------------
# Técnicos
# ---------------------------------------------------------------------------
def list_technicians(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    include_inactive: bool = False,
    search: Optional[str] = None,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Technician).where(Technician.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(Technician.store_id == scope_store)
    if not include_inactive:
        stmt = stmt.where(Technician.is_active.is_(True))
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Technician.name).like(like),
                func.coalesce(Technician.phone, "").like(f"%{search.strip()}%"),
            )
        )
    technicians = db.scalars(stmt.order_by(Technician.name)).all()
    ids = [technician.id for technician in technicians]
    active_counts: dict[int, int] = {}
    total_counts: dict[int, int] = {}
    if ids:
        rows = db.execute(
            select(
                MaintenanceOrder.technician_id,
                func.count(MaintenanceOrder.id),
                func.count(case((MaintenanceOrder.status == "en_servicio", 1))),
            )
            .where(MaintenanceOrder.technician_id.in_(ids))
            .group_by(MaintenanceOrder.technician_id)
        ).all()
        for technician_id, total, active in rows:
            total_counts[int(technician_id)] = int(total)
            active_counts[int(technician_id)] = int(active)
    stores: dict[int, Store] = {}
    for technician in technicians:
        if technician.store_id not in stores:
            store = db.get(Store, technician.store_id)
            if store is not None:
                stores[technician.store_id] = store
    return [
        serialize_technician(
            technician,
            store=stores.get(technician.store_id),
            active_orders=active_counts.get(technician.id, 0),
            order_count=total_counts.get(technician.id, 0),
        )
        for technician in technicians
    ]


def _assert_unique_technician(
    db: Session,
    *,
    store_id: int,
    name: str,
    exclude_id: Optional[int] = None,
) -> None:
    stmt = select(Technician.id).where(
        Technician.store_id == store_id,
        func.lower(Technician.name) == name.lower(),
        Technician.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(Technician.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError(
            "Ya existe un técnico con ese nombre en la tienda.",
            409,
            {"name": "Nombre duplicado."},
        )


def create_technician(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(db, actor, data.get("store_id"), required=True, active=True)
    name = require_text(data, "name", "El nombre del técnico", 2, 150)
    phone = validate_phone(optional_text(data, "phone", "El teléfono", 30))
    _assert_unique_technician(db, store_id=store_id, name=name)
    technician = Technician(store_id=store_id, name=name, phone=phone, is_active=True)
    db.add(technician)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_technician",
        entity_type="technician",
        entity_id=technician.id,
        store_id=store_id,
        details={"name": name},
    )
    return serialize_technician(technician, store=db.get(Store, store_id))


def update_technician(db: Session, actor: User, technician_id: int, data: dict[str, Any]) -> dict:
    technician = _get_technician(db, technician_id)
    if actor.role != "superadministrador" and int(technician.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este técnico.", 403)
    if "name" in data:
        name = require_text(data, "name", "El nombre del técnico", 2, 150)
        _assert_unique_technician(db, store_id=technician.store_id, name=name, exclude_id=technician.id)
        technician.name = name
    if "phone" in data:
        technician.phone = validate_phone(optional_text(data, "phone", "El teléfono", 30))
    if "is_active" in data:
        technician.is_active = parse_bool(data.get("is_active"), default=technician.is_active)
    log_audit(
        db,
        user=actor,
        action="update_technician",
        entity_type="technician",
        entity_id=technician.id,
        store_id=technician.store_id,
        details={key: str(data.get(key)) for key in ("name", "phone", "is_active") if key in data},
    )
    return serialize_technician(technician, store=db.get(Store, technician.store_id))


def delete_technician(db: Session, actor: User, technician_id: int) -> None:
    technician = _get_technician(db, technician_id)
    if actor.role != "superadministrador" and int(technician.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este técnico.", 403)
    active_orders = db.execute(
        select(func.count(MaintenanceOrder.id)).where(
            MaintenanceOrder.technician_id == technician.id,
            MaintenanceOrder.status == "en_servicio",
        )
    ).scalar_one()
    if active_orders:
        raise ApiError(
            "No puedes eliminar un técnico con órdenes en servicio. Devuélvelas o cancélalas primero.",
            409,
        )
    technician.is_active = False
    technician.deleted_at = _now()
    log_audit(
        db,
        user=actor,
        action="delete_technician",
        entity_type="technician",
        entity_id=technician.id,
        store_id=technician.store_id,
        details={"name": technician.name},
    )


# ---------------------------------------------------------------------------
# Tipos de reparación
# ---------------------------------------------------------------------------
def list_repair_types(
    db: Session,
    *,
    include_inactive: bool = False,
    search: Optional[str] = None,
) -> list[dict]:
    stmt = select(RepairType).where(RepairType.deleted_at.is_(None))
    if not include_inactive:
        stmt = stmt.where(RepairType.is_active.is_(True))
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(RepairType.name).like(like),
                func.lower(func.coalesce(RepairType.description, "")).like(like),
            )
        )
    repair_types = db.scalars(stmt.order_by(RepairType.name)).all()
    ids = [repair_type.id for repair_type in repair_types]
    counts: dict[int, int] = {}
    if ids:
        rows = db.execute(
            select(MaintenanceOrder.repair_type_id, func.count(MaintenanceOrder.id))
            .where(MaintenanceOrder.repair_type_id.in_(ids))
            .group_by(MaintenanceOrder.repair_type_id)
        ).all()
        counts = {int(repair_type_id): int(total) for repair_type_id, total in rows}
    return [
        serialize_repair_type(repair_type, order_count=counts.get(repair_type.id, 0))
        for repair_type in repair_types
    ]


def _assert_unique_repair_type(db: Session, name: str, exclude_id: Optional[int] = None) -> None:
    stmt = select(RepairType.id).where(
        func.lower(RepairType.name) == name.lower(),
        RepairType.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(RepairType.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError(
            "Ya existe un tipo de reparación con ese nombre.",
            409,
            {"name": "Nombre duplicado."},
        )


def create_repair_type(db: Session, actor: User, data: dict[str, Any]) -> dict:
    name = require_text(data, "name", "El nombre del tipo de reparación", 2, 150)
    default_hours = _parse_hours(data.get("default_hours", 24), "Las horas por defecto", maximum=999)
    description = optional_text(data, "description", "La descripción", 1000)
    _assert_unique_repair_type(db, name)
    repair_type = RepairType(
        name=name,
        default_hours=default_hours,
        description=description,
        is_active=parse_bool(data.get("is_active"), default=True),
    )
    db.add(repair_type)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_repair_type",
        entity_type="repair_type",
        entity_id=repair_type.id,
        details={"name": name, "default_hours": str(default_hours)},
    )
    return serialize_repair_type(repair_type)


def update_repair_type(db: Session, actor: User, repair_type_id: int, data: dict[str, Any]) -> dict:
    repair_type = _get_repair_type(db, repair_type_id)
    if "name" in data:
        name = require_text(data, "name", "El nombre del tipo de reparación", 2, 150)
        _assert_unique_repair_type(db, name, exclude_id=repair_type.id)
        repair_type.name = name
    if "default_hours" in data:
        repair_type.default_hours = _parse_hours(data.get("default_hours"), "Las horas por defecto", maximum=999)
    if "description" in data:
        repair_type.description = optional_text(data, "description", "La descripción", 1000)
    if "is_active" in data:
        repair_type.is_active = parse_bool(data.get("is_active"), default=repair_type.is_active)
    log_audit(
        db,
        user=actor,
        action="update_repair_type",
        entity_type="repair_type",
        entity_id=repair_type.id,
        details={key: str(data.get(key)) for key in ("name", "default_hours", "is_active") if key in data},
    )
    return serialize_repair_type(repair_type)


def delete_repair_type(db: Session, actor: User, repair_type_id: int) -> None:
    repair_type = _get_repair_type(db, repair_type_id)
    active_orders = db.execute(
        select(func.count(MaintenanceOrder.id)).where(
            MaintenanceOrder.repair_type_id == repair_type.id,
            MaintenanceOrder.status == "en_servicio",
        )
    ).scalar_one()
    if active_orders:
        raise ApiError(
            "No puedes eliminar un tipo de reparación con órdenes en servicio.",
            409,
        )
    repair_type.is_active = False
    repair_type.deleted_at = _now()
    log_audit(
        db,
        user=actor,
        action="delete_repair_type",
        entity_type="repair_type",
        entity_id=repair_type.id,
        details={"name": repair_type.name},
    )


# ---------------------------------------------------------------------------
# Órdenes de mantenimiento
# ---------------------------------------------------------------------------
def get_maintenance_options(db: Session, actor: User, store_id: Optional[int] = None) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id, required=True, active=True)
    store = db.get(Store, scope_store)
    technicians = db.scalars(
        select(Technician)
        .where(
            Technician.store_id == scope_store,
            Technician.is_active.is_(True),
            Technician.deleted_at.is_(None),
        )
        .order_by(Technician.name)
    ).all()
    repair_types = db.scalars(
        select(RepairType)
        .where(RepairType.is_active.is_(True), RepairType.deleted_at.is_(None))
        .order_by(RepairType.name)
    ).all()
    devices = db.scalars(
        select(Device)
        .where(
            Device.store_id == scope_store,
            Device.status == "en_stock",
            Device.deleted_at.is_(None),
        )
        .order_by(Device.brand, Device.model, Device.id)
    ).all()
    categories = db.scalars(
        select(Category)
        .where(
            Category.control_type == "serializado",
            Category.is_active.is_(True),
            Category.deleted_at.is_(None),
        )
        .order_by(Category.name)
    ).all()
    return {
        "store_id": scope_store,
        "store_name": store.name if store else None,
        "technicians": [serialize_technician(technician, store=store) for technician in technicians],
        "repair_types": [serialize_repair_type(repair_type) for repair_type in repair_types],
        "devices": [serialize_device(db, device) for device in devices],
        "categories": [
            {"id": category.id, "name": category.name} for category in categories
        ],
        "maintenance_alert": True,
    }


def list_maintenance(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    overdue: bool = False,
    origin: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(MaintenanceOrder)
    if scope_store is not None:
        stmt = stmt.where(MaintenanceOrder.store_id == scope_store)
    if origin == "externo":
        stmt = stmt.where(MaintenanceOrder.is_external.is_(True))
    elif origin == "interno":
        stmt = stmt.where(MaintenanceOrder.is_external.is_(False))
    elif origin not in (None, "", "todos"):
        raise ApiError(
            "El origen del equipo no es válido.",
            422,
            {"origin": "Usa externo, interno o todos."},
        )
    if status:
        stmt = stmt.where(
            MaintenanceOrder.status
            == validate_choice(status, MAINTENANCE_STATUSES, "El estado del mantenimiento", "status")
        )
    if overdue:
        now = _now()
        stmt = stmt.where(
            MaintenanceOrder.status == "en_servicio",
            MaintenanceOrder.due_at < now,
            or_(
                MaintenanceOrder.postponed_until.is_(None),
                MaintenanceOrder.postponed_until <= now,
            ),
        )
    if search:
        value = search.strip()
        like = f"%{value.lower()}%"
        device_match = select(Device.id).where(
            or_(
                Device.imei.like(f"%{value}%"),
                func.lower(Device.brand).like(like),
                func.lower(Device.model).like(like),
            )
        )
        technician_match = select(Technician.id).where(func.lower(Technician.name).like(like))
        repair_match = select(RepairType.id).where(func.lower(RepairType.name).like(like))
        stmt = stmt.where(
            or_(
                MaintenanceOrder.device_id.in_(device_match),
                MaintenanceOrder.technician_id.in_(technician_match),
                MaintenanceOrder.repair_type_id.in_(repair_match),
                func.lower(func.coalesce(MaintenanceOrder.comment, "")).like(like),
                func.lower(func.coalesce(MaintenanceOrder.notes, "")).like(like),
                func.lower(func.coalesce(MaintenanceOrder.customer_name, "")).like(like),
                func.lower(func.coalesce(MaintenanceOrder.external_brand, "")).like(like),
                func.lower(func.coalesce(MaintenanceOrder.external_model, "")).like(like),
                func.lower(func.coalesce(MaintenanceOrder.external_serial, "")).like(like),
            )
        )

    priority = case(
        (MaintenanceOrder.status == "en_servicio", 0),
        (MaintenanceOrder.status == "devuelto", 1),
        else_=2,
    )
    orders = db.scalars(
        stmt.order_by(priority, MaintenanceOrder.due_at.asc(), MaintenanceOrder.id.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    return [serialize_maintenance_order(db, order) for order in orders]


def list_pending_repairs(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
) -> list[dict]:
    """Equipos en stock marcados con reparación pendiente."""
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Device).where(
        Device.repair_pending.is_(True),
        Device.status == "en_stock",
        Device.deleted_at.is_(None),
    )
    if scope_store is not None:
        stmt = stmt.where(Device.store_id == scope_store)
    devices = db.scalars(
        stmt.order_by(Device.updated_at.desc(), Device.id.desc())
    ).all()
    return [serialize_device(db, device) for device in devices]


def clear_pending_repair(db: Session, actor: User, device_id: int) -> dict:
    """Marca como resuelta la reparación pendiente de un equipo en stock."""
    device = db.scalars(
        select(Device).where(Device.id == device_id).with_for_update()
    ).first()
    if device is None or device.deleted_at is not None:
        raise ApiError("El equipo no existe.", 404)
    if actor.role != "superadministrador" and int(device.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a este equipo.", 403)
    if device.status != "en_stock":
        raise ApiError(
            "El equipo no está en stock; no se puede marcar la reparación como resuelta.",
            409,
            {"device_id": f"Estado actual: {device.status}."},
        )
    if not device.repair_pending:
        return serialize_device(db, device)

    device.repair_pending = False
    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=device.store_id,
            user_id=actor.id,
            event_type="cambio_estado",
            description="Reparación pendiente marcada como resuelta desde Mantenimientos.",
            event_metadata={"repair_pending": False, "source": "maintenance"},
        )
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="clear_repair_pending",
        entity_type="device",
        entity_id=device.id,
        store_id=device.store_id,
        details={"imei": device.imei},
    )
    return serialize_device(db, device)


def get_maintenance(db: Session, actor: User, order_id: int) -> dict:
    order = _get_order(db, order_id)
    _assert_order_access(actor, order)
    return serialize_maintenance_order(db, order, include_events=True)


def create_maintenance(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(db, actor, data.get("store_id"), required=True, active=True)
    store = db.get(Store, store_id)

    raw_device_id = data.get("device_id")
    is_external = parse_bool(data.get("is_external"), False) or raw_device_id in (None, "")
    device: Optional[Device] = None
    if not is_external:
        device_id = require_int(data, "device_id", "El equipo")
        device = db.scalars(
            select(Device).where(Device.id == device_id).with_for_update()
        ).first()
        if device is None or device.deleted_at is not None:
            raise ApiError("El equipo no existe.", 404)
        if int(device.store_id) != int(store_id):
            raise ApiError("El equipo no pertenece a la tienda seleccionada.", 403)
        if device.status != "en_stock":
            raise ApiError(
                "El equipo no está disponible para enviar a servicio.",
                409,
                {"device_id": f"Estado actual: {device.status}."},
            )

    technician_id = require_int(data, "technician_id", "El técnico")
    technician = _get_technician(db, technician_id, store_id=store_id)
    if not technician.is_active:
        raise ApiError("El técnico está inactivo.", 422, {"technician_id": "Selecciona un técnico activo."})

    repair_type_id = require_int(data, "repair_type_id", "El tipo de reparación")
    repair_type = _get_repair_type(db, repair_type_id)
    if not repair_type.is_active:
        raise ApiError(
            "El tipo de reparación está inactivo.",
            422,
            {"repair_type_id": "Selecciona un tipo activo."},
        )

    raw_hours = data.get("estimated_hours")
    estimated_hours = (
        _parse_hours(raw_hours, "Las horas estimadas")
        if raw_hours not in (None, "")
        else Decimal(str(repair_type.default_hours or 24))
    )
    comment = optional_text(data, "comment", "El comentario", 2000)
    notes = optional_text(data, "notes", "Las notas", 2000)

    customer_name = None
    customer_phone = None
    customer_document = None
    external_brand = None
    external_model = None
    external_color = None
    external_serial = None
    serial_kind = "imei"
    customer_charge = Decimal("0")
    payment_method = None
    warranty_intake = False
    added_to_inventory = False

    if is_external:
        customer_name = require_text(data, "customer_name", "El nombre del cliente", 2, 150)
        customer_phone = validate_phone(
            optional_text(data, "customer_phone", "El teléfono del cliente", 30)
        )
        if not customer_phone:
            raise ApiError(
                "El teléfono del cliente es obligatorio.",
                422,
                {"customer_phone": "Escribe un teléfono de contacto."},
            )
        customer_document = optional_text(data, "customer_document", "El documento", 30)
        external_brand = require_text(data, "external_brand", "La marca del equipo", 2, 80)
        external_model = require_text(data, "external_model", "El modelo del equipo", 2, 120)
        external_color = optional_text(data, "external_color", "El color del equipo", 60)
        serial_kind = validate_choice(
            str(data.get("serial_kind") or "imei"),
            ("imei", "serial", "codigo"),
            "El tipo de identificador",
            "serial_kind",
        )
        external_serial = require_text(data, "external_serial", "El IMEI o serial", 3, 120)
        if serial_kind == "imei":
            external_serial = validate_imei(external_serial, "external_serial")
        customer_charge = to_money(
            data.get("customer_charge", 0), "El valor cobrado al cliente"
        )
        if data.get("payment_method") not in (None, ""):
            payment_method = validate_choice(
                str(data.get("payment_method")),
                ("efectivo", "transferencia", "tarjeta", "mixto"),
                "El método de pago",
                "payment_method",
            )
        warranty_intake = parse_bool(data.get("warranty_intake"), False)
        added_to_inventory = parse_bool(data.get("add_to_inventory"), False)
        if added_to_inventory and not warranty_intake:
            raise ApiError(
                "Solo los equipos en garantía previa pueden agregarse al inventario.",
                422,
                {"add_to_inventory": "Marca primero la garantía previa."},
            )
        if added_to_inventory:
            category_id = require_int(data, "category_id", "La categoría del equipo")
            category = db.get(Category, category_id)
            if (
                category is None
                or category.deleted_at is not None
                or category.control_type != "serializado"
            ):
                raise ApiError(
                    "Selecciona una categoría serializada válida.",
                    422,
                    {"category_id": "Categoría no válida."},
                )
            seed = external_serial if serial_kind == "imei" else None
            if seed is None and not allows_generated_serial(category):
                raise ApiError(
                    "Para registrar el equipo en esta categoría necesitas su IMEI de 15 dígitos.",
                    422,
                    {"serial_kind": "Cambia el identificador a IMEI."},
                )
            imei = resolve_serial(db, category, seed)
            if db.execute(
                select(Device.id)
                .where(Device.imei == imei, Device.deleted_at.is_(None))
                .limit(1)
            ).scalar_one_or_none() is not None:
                raise ApiError(
                    "Ya existe un equipo registrado con ese IMEI.",
                    409,
                    {"external_serial": "El IMEI ya está en el inventario."},
                )
            device = Device(
                imei=imei,
                category_id=category.id,
                brand=external_brand,
                model=external_model,
                color=external_color,
                serial_number=external_serial,
                condition="recibido",
                observations=(
                    f"Ingreso por garantía previa al sistema. Cliente: {customer_name} "
                    f"· {customer_phone}"
                ),
                purchase_price=Decimal("0"),
                sale_price=to_money(data.get("sale_price", 0), "El precio de venta"),
                store_id=store_id,
                status="en_servicio",
                created_by=actor.id,
            )
            db.add(device)
            db.flush()
            code_service.assign_device_codes(db, device)
            db.flush()

    sent_at = _now()
    due_at = sent_at + timedelta(hours=float(estimated_hours))
    order = MaintenanceOrder(
        device_id=device.id if device else None,
        store_id=store_id,
        technician_id=technician.id,
        repair_type_id=repair_type.id,
        comment=comment,
        estimated_hours=estimated_hours,
        sent_at=sent_at,
        due_at=due_at,
        cost=Decimal("0"),
        notes=notes,
        status="en_servicio",
        is_external=is_external,
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_document=customer_document,
        external_brand=external_brand,
        external_model=external_model,
        external_color=external_color,
        external_serial=external_serial,
        serial_kind=serial_kind,
        customer_charge=customer_charge,
        payment_method=payment_method,
        warranty_intake=warranty_intake,
        added_to_inventory=added_to_inventory,
        created_by=actor.id,
    )
    db.add(order)
    db.flush()

    if device is not None:
        device.status = "en_servicio"
        db.add(
            DeviceEvent(
                device_id=device.id,
                store_id=store_id,
                user_id=actor.id,
                event_type="servicio",
                description=(
                    f"Equipo enviado a servicio con {technician.name} ({repair_type.name}). "
                    f"Tiempo estimado: {float(estimated_hours):g} horas."
                ),
                maintenance_order_id=order.id,
                event_metadata={
                    "maintenance_order_id": order.id,
                    "technician_id": technician.id,
                    "repair_type_id": repair_type.id,
                    "estimated_hours": str(estimated_hours),
                    "due_at": due_at.isoformat(),
                    "repair_pending": bool(device.repair_pending),
                    "is_external": is_external,
                },
            )
        )
    log_audit(
        db,
        user=actor,
        action="create_maintenance",
        entity_type="maintenance_order",
        entity_id=order.id,
        store_id=store_id,
        details={
            "device_id": device.id if device else None,
            "imei": device.imei if device else external_serial,
            "technician_id": technician.id,
            "repair_type_id": repair_type.id,
            "estimated_hours": str(estimated_hours),
            "due_at": due_at.isoformat(),
            "is_external": is_external,
            "customer_name": customer_name,
            "customer_charge": str(customer_charge),
            "warranty_intake": warranty_intake,
            "added_to_inventory": added_to_inventory,
        },
    )
    return serialize_maintenance_order(db, order)



def return_maintenance(db: Session, actor: User, order_id: int, data: dict[str, Any]) -> dict:
    order = _get_order(db, order_id, lock=True)
    _assert_order_access(actor, order)
    if order.status != "en_servicio":
        raise ApiError("Solo se pueden devolver órdenes en servicio.", 409, {"status": order.status})
    cost = to_money(data.get("cost", 0), "El costo")
    notes = optional_text(data, "notes", "Las notas", 2000)
    cost_source = validate_choice(
        str(data.get("cost_source") or "plante"),
        COST_SOURCES,
        "El origen del costo",
        "cost_source",
    )
    store = db.get(Store, order.store_id)

    device: Optional[Device] = None
    if order.device_id is not None:
        device = db.scalars(
            select(Device).where(Device.id == order.device_id).with_for_update()
        ).first()
        if device is None or device.deleted_at is not None:
            raise ApiError("El equipo de la orden ya no existe.", 409)
        if device.status != "en_servicio":
            raise ApiError(
                "El equipo ya no está en servicio; revisa el inventario antes de devolver la orden.",
                409,
                {"device_id": f"Estado actual: {device.status}."},
            )

    if device is not None and cost > 0:
        claim_number = db.scalar(
            select(WarrantyClaim.claim_number).where(
                WarrantyClaim.device_id == device.id,
                WarrantyClaim.deleted_at.is_(None),
                WarrantyClaim.status.in_(("recibida", "en_reparacion", "lista")),
                WarrantyClaim.local_cost > 0,
            )
        )
        if claim_number:
            raise ApiError(
                f"El costo de este arreglo ya se registró en la garantía {claim_number}. "
                "Deja el costo en 0 para no descontarlo dos veces.",
                409,
                {"cost": "Ya registrado en la garantía."},
            )

    returned_at = _now()
    was_pending = bool(device.repair_pending) if device is not None else False
    order.status = "devuelto"
    order.returned_at = returned_at
    order.cost = cost
    order.cost_source = cost_source
    if notes:
        order.notes = notes

    cash_movement = None
    if order.is_external:
        customer_charge = to_money(
            data.get("customer_charge", order.customer_charge or 0),
            "El valor cobrado al cliente",
        )
        payment_method = data.get("payment_method") or order.payment_method or "efectivo"
        payment_method = validate_choice(
            str(payment_method),
            ("efectivo", "transferencia", "tarjeta", "mixto"),
            "El método de pago",
            "payment_method",
        )
        order.customer_charge = customer_charge
        order.payment_method = payment_method
        if customer_charge > 0 and payment_method == "efectivo":
            cash_movement = CashMovement(
                store_id=order.store_id,
                user_id=actor.id,
                business_date=_business_date(db, store),
                movement_type="ingreso",
                concept=f"Reparación externa #{order.id} · {order.customer_name or 'Cliente'}",
                amount=customer_charge,
                payment_method="efectivo",
                reference_type="maintenance",
                reference_id=order.id,
            )
            db.add(cash_movement)
            db.flush()
            order.cash_movement_id = cash_movement.id

    cost_movement = None
    if cost_source == "caja" and cost > 0:
        title = (
            f"{device.brand} {device.model}"
            if device is not None
            else f"{order.external_brand} {order.external_model}"
        )
        cost_movement = cash_service.add_movements(
            db,
            actor,
            store,
            movement_type="egreso",
            concept=f"Mantenimiento #{order.id} · {title}",
            method="efectivo",
            breakdown=None,
            total=cost,
            reference_type="maintenance_cost",
            reference_id=order.id,
        )[0]
        order.cost_movement_id = cost_movement.id

    if device is not None:
        device.status = "en_stock"
        device.repair_pending = False
        # El costo real de la reparación se suma al costo del equipo para que
        # el margen y el plante reflejen lo invertido.
        device.purchase_price = Decimal(str(device.purchase_price or 0)) + cost
        # El plante descuenta el arreglo desde la orden (o la caja lo pagó), así
        # que se aparta de lo que se resta como compra del equipo.
        device.repair_cost = Decimal(str(device.repair_cost or 0)) + cost
        db.add(
            DeviceEvent(
                device_id=device.id,
                store_id=order.store_id,
                user_id=actor.id,
                event_type="retorno",
                description=(
                    f"Equipo devuelto del servicio técnico. Costo: {float(cost):.2f}"
                    + (f" (descontado de {'la caja del día' if cost_source == 'caja' else 'plante'})." if cost > 0 else ".")
                    + (" Reparación pendiente resuelta." if was_pending else "")
                    + (" Cobro externo registrado." if order.is_external else "")
                ),
                maintenance_order_id=order.id,
                event_metadata={
                    "maintenance_order_id": order.id,
                    "cost": str(cost),
                    "cost_source": cost_source,
                    "returned_at": returned_at.isoformat(),
                    "repair_pending_cleared": was_pending,
                    "is_external": bool(order.is_external),
                    "customer_charge": str(order.customer_charge or 0),
                },
            )
        )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="return_maintenance",
        entity_type="maintenance_order",
        entity_id=order.id,
        store_id=order.store_id,
        details={
            "device_id": device.id if device else None,
            "imei": device.imei if device else order.external_serial,
            "cost": str(cost),
            "is_external": bool(order.is_external),
            "customer_charge": str(order.customer_charge or 0),
            "cash_movement_id": cash_movement.id if cash_movement else None,
            "cost_source": cost_source,
            "cost_movement_id": cost_movement.id if cost_movement else None,
        },
    )
    return serialize_maintenance_order(db, order)


def cancel_maintenance(db: Session, actor: User, order_id: int, data: dict[str, Any]) -> dict:
    order = _get_order(db, order_id, lock=True)
    _assert_order_access(actor, order)
    if order.status != "en_servicio":
        raise ApiError("Solo se pueden cancelar órdenes en servicio.", 409, {"status": order.status})
    reason = require_text(data, "reason", "El motivo de la cancelación", 5, 500)

    device = None
    if order.device_id is not None:
        device = db.scalars(
            select(Device).where(Device.id == order.device_id).with_for_update()
        ).first()
        if device is None or device.deleted_at is not None:
            raise ApiError("El equipo de la orden ya no existe.", 409)
        if device.status != "en_servicio":
            raise ApiError(
                "El equipo ya no está en servicio; revisa el inventario antes de cancelar la orden.",
                409,
                {"device_id": f"Estado actual: {device.status}."},
            )

    order.status = "cancelado"
    order.notes = (order.notes + "\n" if order.notes else "") + f"[Cancelado] {reason}"
    if device is not None:
        device.status = "en_stock"
        db.add(
            DeviceEvent(
                device_id=device.id,
                store_id=order.store_id,
                user_id=actor.id,
                event_type="retorno",
                description=f"Servicio cancelado. Motivo: {reason}",
                maintenance_order_id=order.id,
                event_metadata={"maintenance_order_id": order.id, "reason": reason},
            )
        )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="cancel_maintenance",
        entity_type="maintenance_order",
        entity_id=order.id,
        store_id=order.store_id,
        details={"device_id": device.id if device else None, "reason": reason},
    )
    return serialize_maintenance_order(db, order)


def contact_maintenance(db: Session, actor: User, order_id: int, data: dict[str, Any]) -> dict:
    order = _get_order(db, order_id, lock=True)
    _assert_order_access(actor, order)
    if order.status != "en_servicio":
        raise ApiError("Solo se pueden contactar órdenes en servicio.", 409, {"status": order.status})
    note = require_text(data, "note", "La nota de contacto", 3, 500)
    contacted_at = _now()
    order.contacted_at = contacted_at
    order.contact_note = note
    if order.device_id is not None:
        db.add(
            DeviceEvent(
                device_id=order.device_id,
                store_id=order.store_id,
                user_id=actor.id,
                event_type="contacto",
                description=f"Contacto con el técnico: {note}",
                maintenance_order_id=order.id,
                event_metadata={"maintenance_order_id": order.id, "note": note},
            )
        )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="contact_maintenance",
        entity_type="maintenance_order",
        entity_id=order.id,
        store_id=order.store_id,
        details={"note": note},
    )
    return serialize_maintenance_order(db, order)


def postpone_maintenance(db: Session, actor: User, order_id: int, data: dict[str, Any]) -> dict:
    order = _get_order(db, order_id, lock=True)
    _assert_order_access(actor, order)
    if order.status != "en_servicio":
        raise ApiError("Solo se pueden posponer órdenes en servicio.", 409, {"status": order.status})
    store = db.get(Store, order.store_id)
    postponed_until = _parse_local_datetime(
        data.get("postponed_until"),
        store,
        "postponed_until",
        "La nueva fecha de entrega",
    )
    if postponed_until <= _now():
        raise ApiError(
            "La nueva fecha debe ser posterior a la actual.",
            422,
            {"postponed_until": "Elige una fecha futura."},
        )
    note = optional_text(data, "note", "La nota", 500)
    order.postponed_until = postponed_until
    if note:
        order.contact_note = note
    if order.device_id is not None:
        db.add(
            DeviceEvent(
                device_id=order.device_id,
                store_id=order.store_id,
                user_id=actor.id,
                event_type="otro",
                description=(
                    "Servicio pospuesto hasta "
                    + postponed_until.astimezone(ZoneInfo(store.timezone or Config.STORE_TIMEZONE)).strftime("%Y-%m-%d %H:%M")
                    + (f". {note}" if note else "")
                ),
                maintenance_order_id=order.id,
                event_metadata={
                    "maintenance_order_id": order.id,
                    "postponed_until": postponed_until.isoformat(),
                    "note": note,
                },
            )
        )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="postpone_maintenance",
        entity_type="maintenance_order",
        entity_id=order.id,
        store_id=order.store_id,
        details={"postponed_until": postponed_until.isoformat(), "note": note},
    )
    return serialize_maintenance_order(db, order)


def get_invoice_payload(db: Session, actor: User, order_id: int) -> dict:
    """Datos para la factura imprimible de una reparación."""
    order = _get_order(db, order_id)
    _assert_order_access(actor, order)
    store = db.get(Store, order.store_id)
    device = db.get(Device, order.device_id) if order.device_id else None
    technician = db.get(Technician, order.technician_id)
    repair_type = db.get(RepairType, order.repair_type_id)
    total = order.customer_charge if order.is_external else order.cost
    return {
        "order": serialize_maintenance_order(db, order),
        "store": store,
        "device": device,
        "technician": technician,
        "repair_type": repair_type,
        "total": float(total or 0),
        "generated_at": _now(),
    }
