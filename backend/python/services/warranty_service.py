"""Reclamos de garantía sobre equipos vendidos y cambio por equipo del inventario.

Reglas del módulo:
- Un reclamo solo puede abrirse sobre un equipo que este punto de venta vendió
  en una venta completada; la vigencia se mide en días desde la fecha de venta.
- Al recibir el equipo, este vuelve al inventario (estado `en_stock`) y queda
  marcado como reparación pendiente, que es la lista de Mantenimientos.
- En un cambio, el equipo recibido y el entregado se valoran por su costo de
  compra. Solo se cobra al cliente la diferencia cuando el entregado cuesta más;
  esa diferencia entra a caja con su método de pago.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import Date, case, func, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import (
    CashMovement,
    Category,
    Device,
    DeviceEvent,
    MaintenanceOrder,
    Person,
    RepairType,
    Sale,
    SaleItem,
    Setting,
    Store,
    User,
    WarrantyClaim,
)
from services import cash_service, code_service, purchase_service
from services.device_identity import serial_label
from services.settings_service import effective_warranty_days
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.serializers import serialize_warranty_claim
from utils.validations import (
    PAYMENT_METHODS,
    optional_text,
    parse_bool,
    parse_optional_int,
    require_text,
    to_money,
    validate_choice,
)

logger = logging.getLogger(__name__)

OPEN_STATUSES = ("recibida", "en_reparacion", "lista")
TERMINAL_STATUSES = ("entregado", "cambiado", "anulado")
RESPONSIBLES = ("local", "cliente", "compartido")
COST_SOURCES = ("plante", "caja")
COST_SOURCE_TEXT = {"plante": "el plante", "caja": "la caja del día"}
RESPONSIBLE_TEXT = {
    "local": "responde el local",
    "cliente": "responde el cliente",
    "compartido": "responden el local y el cliente",
}
BREAKDOWN_METHODS = ("efectivo", "transferencia", "tarjeta")
TRANSITIONS: dict[str, set[str]] = {
    "recibida": {"en_reparacion", "lista", "entregado", "anulado"},
    "en_reparacion": {"lista", "entregado", "anulado"},
    "lista": {"en_reparacion", "entregado", "anulado"},
    "entregado": set(),
    "cambiado": set(),
    "anulado": set(),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _money(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _business_date(db: Session, store: Store) -> date:
    return db.execute(
        select(func.timezone(store.timezone, func.now()).cast(Date))
    ).scalar_one()


def _local_date(store: Store, moment: Optional[datetime]) -> date:
    if moment is None:
        raise ApiError("El registro no tiene fecha válida.", 409)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(_zone(store.timezone or Config.STORE_TIMEZONE)).date()


def _zone(name: str):
    from zoneinfo import ZoneInfo

    return ZoneInfo(name)


def _is_cost_hidden(actor: User) -> bool:
    return actor.role == "vendedor"


def _mask_claim(actor: User, payload: dict) -> dict:
    """El vendedor no ve costos de compra; sí el importe a cobrar en caja."""
    if not _is_cost_hidden(actor):
        return payload
    masked = dict(payload)
    for key in ("credit_value", "exchange_value"):
        masked[key] = None
    for side in ("device", "replacement"):
        item = masked.get(side)
        if isinstance(item, dict):
            item = dict(item)
            item.pop("purchase_price", None)
            masked[side] = item
    return masked


def _get_claim(db: Session, claim_id: int, *, lock: bool = False) -> WarrantyClaim:
    stmt = select(WarrantyClaim).where(WarrantyClaim.id == claim_id)
    if lock:
        stmt = stmt.with_for_update()
    claim = db.scalars(stmt).first()
    if claim is None or claim.deleted_at is not None:
        raise ApiError("El reclamo de garantía no existe.", 404)
    return claim


def _assert_claim_access(actor: User, claim: WarrantyClaim) -> None:
    if actor.role != "superadministrador" and int(claim.store_id) != int(
        actor.store_id or 0
    ):
        raise ApiError("No tienes acceso a este reclamo de garantía.", 403)


def _device_row(db: Session, device_id: int) -> Device:
    device = db.scalars(
        select(Device).where(Device.id == device_id).with_for_update()
    ).first()
    if device is None or device.deleted_at is not None:
        raise ApiError("El dispositivo no existe.", 404)
    return device


def _find_sale(
    db: Session, device_id: int, sale_id: Optional[int]
) -> tuple[SaleItem, Sale]:
    stmt = (
        select(SaleItem, Sale)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(
            SaleItem.device_id == device_id,
            Sale.status == "completada",
            Sale.deleted_at.is_(None),
        )
    )
    if sale_id:
        stmt = stmt.where(Sale.id == sale_id)
    row = db.execute(
        stmt.order_by(Sale.created_at.desc(), Sale.id.desc(), SaleItem.id.desc()).limit(1)
    ).first()
    if row is None:
        raise ApiError(
            "Este equipo no tiene una venta completada registrada. "
            "La garantía solo aplica sobre equipos vendidos en esta tienda.",
            409,
            {"device_id": "No hay venta de origen para el equipo."},
        )
    return row[0], row[1]


def _open_claim(db: Session, device_id: int) -> Optional[WarrantyClaim]:
    return db.scalars(
        select(WarrantyClaim)
        .where(
            WarrantyClaim.device_id == device_id,
            WarrantyClaim.status.in_(OPEN_STATUSES),
            WarrantyClaim.deleted_at.is_(None),
        )
        .order_by(WarrantyClaim.id.desc())
        .limit(1)
    ).first()


def _claim_event(
    db: Session,
    *,
    device: Device,
    claim: WarrantyClaim,
    actor: User,
    description: str,
    person_id: Optional[int] = None,
    sale_id: Optional[int] = None,
    metadata: Optional[dict] = None,
) -> None:
    payload = {"claim_id": claim.id, "claim_number": claim.claim_number}
    payload.update(metadata or {})
    db.add(
        DeviceEvent(
            device_id=device.id,
            store_id=device.store_id,
            user_id=actor.id,
            person_id=person_id if person_id is not None else claim.person_id,
            event_type="garantia",
            description=description,
            sale_id=sale_id,
            event_metadata=payload,
        )
    )


def _payment_breakdown(data: dict[str, Any], *, method: str, total: Decimal) -> dict:
    if method != "mixto":
        return {}
    raw = data.get("payment_breakdown")
    if not isinstance(raw, dict):
        raise ApiError(
            "El pago mixto necesita el desglose por método.",
            422,
            {"payment_breakdown": "Indica cuánto va en efectivo, transferencia o tarjeta."},
        )
    parts: dict[str, Decimal] = {}
    for key in BREAKDOWN_METHODS:
        if key not in raw or raw.get(key) in (None, ""):
            continue
        amount = to_money(raw.get(key), f"El monto en {key}")
        if amount > 0:
            parts[key] = amount
    if len(parts) < 2:
        raise ApiError(
            "El pago mixto debe combinar al menos dos métodos.",
            422,
            {"payment_breakdown": "Usa dos o más métodos con valor mayor que cero."},
        )
    if sum(parts.values(), Decimal("0")) != total:
        raise ApiError(
            "El desglose del pago no coincide con la diferencia a cobrar.",
            422,
            {"payment_breakdown": f"Diferencia: {_money_text(total)}."},
        )
    return {key: float(value) for key, value in parts.items()}


def _money_text(value: Decimal) -> str:
    return f"{_money(value):,.0f}".replace(",", ".")


def _cash_portion(method: str, breakdown: dict, total: Decimal) -> Decimal:
    if method == "efectivo":
        return total
    if method == "mixto":
        return Decimal(str(breakdown.get("efectivo", 0) or 0))
    return Decimal("0")


def _resolve_device(
    db: Session, actor: User, data: dict[str, Any]
) -> Device:
    device_id = parse_optional_int(data.get("device_id"), "device_id", 1)
    if device_id:
        device = _device_row(db, device_id)
        if actor.role != "superadministrador" and int(device.store_id) != int(
            actor.store_id or 0
        ):
            raise ApiError("No tienes acceso a este dispositivo.", 403)
        return device

    raw_code = str(data.get("imei") or data.get("code") or "").strip()
    if not raw_code:
        raise ApiError(
            "Indica el IMEI o el código del equipo que recibes en garantía.",
            422,
            {"imei": "El equipo es obligatorio."},
        )
    device = db.scalars(
        select(Device)
        .where(Device.imei == raw_code, Device.deleted_at.is_(None))
        .with_for_update()
    ).first()
    if device is None:
        raise ApiError(
            "No hay ningún equipo registrado con ese IMEI o código.",
            404,
            {"imei": "Equipo no encontrado en el inventario."},
        )
    if actor.role != "superadministrador" and int(device.store_id) != int(
        actor.store_id or 0
    ):
        raise ApiError("No tienes acceso a este dispositivo.", 403)
    return device


def _warranty_window(
    db: Session, store: Store, sale: Sale, days: int
) -> tuple[date, date, bool]:
    sale_local = _local_date(store, sale.created_at)
    expires_on = sale_local + timedelta(days=max(1, int(days)))
    today = _business_date(db, store)
    return sale_local, expires_on, today <= expires_on


def get_form_options(db: Session, actor: User, *, store_id: Optional[int] = None) -> dict:
    """Opciones de configuración para el formulario de reclamos de garantía."""
    scope = resolve_store_for_actor(db, actor, store_id)
    repair_types = db.scalars(
        select(RepairType)
        .where(RepairType.deleted_at.is_(None), RepairType.is_active.is_(True))
        .order_by(RepairType.name.asc())
    ).all()
    categories = db.scalars(
        select(Category)
        .where(
            Category.deleted_at.is_(None),
            Category.is_active.is_(True),
            Category.control_type == "serializado",
        )
        .order_by(Category.name.asc())
    ).all()
    days = effective_warranty_days(db, scope) if scope else 365
    return {
        "repair_types": [
            {
                "id": rt.id,
                "name": rt.name,
                "default_hours": float(rt.default_hours or 24),
            }
            for rt in repair_types
        ],
        "categories": [
            {
                "id": cat.id,
                "name": cat.name,
                "control_type": cat.control_type,
            }
            for cat in categories
        ],
        "default_warranty_days": days,
    }


# ---------------------------------------------------------------------------
# Consulta previa (la pantalla la usa para precargar la ficha del equipo)
# ---------------------------------------------------------------------------
def lookup(db: Session, actor: User, *, code: Optional[str] = None) -> dict:
    """Información de garantía de un equipo por IMEI o código interno."""
    value = (code or "").strip()
    if not value:
        raise ApiError(
            "Escribe el IMEI o el código del equipo.",
            422,
            {"imei": "El código es obligatorio."},
        )
    device = db.scalars(
        select(Device).where(Device.imei == value, Device.deleted_at.is_(None))
    ).first()
    if device is None:
        raise ApiError(
            "No hay ningún equipo registrado con ese IMEI o código en el inventario. "
            "Si lo vendiste antes de que estuviera el sistema, puedes recibirlo como venta previa.",
            404,
            {"imei": "Equipo no encontrado en el inventario.", "can_pre_system": True, "code": value},
        )
    if actor.role != "superadministrador" and int(device.store_id) != int(
        actor.store_id or 0
    ):
        raise ApiError("No tienes acceso a este dispositivo.", 403)

    store = db.get(Store, device.store_id)
    if store is None:
        raise ApiError("La tienda del equipo no existe.", 409)
    days = effective_warranty_days(db, device.store_id)
    open_claim = _open_claim(db, device.id)

    payload: dict[str, Any] = {
        "device_id": device.id,
        "imei": device.imei,
        "serial_label": serial_label(device.imei),
        "brand": device.brand,
        "model": device.model,
        "title": f"{device.brand} {device.model}".strip(),
        "color": device.color,
        "memory_gb": device.memory_gb,
        "status": device.status,
        "repair_pending": bool(device.repair_pending),
        "store_id": device.store_id,
        "store_name": store.name if store else None,
        "warranty_days": days,
        "purchase_price": None
        if _is_cost_hidden(actor)
        else float(device.purchase_price or 0),
        "sale": None,
        "customer_name": None,
        "person_id": None,
        "sold_on": None,
        "warranty_expires_on": None,
        "days_left": None,
        "in_warranty": False,
        "reason": None,
        "open_claim": None,
        "previous_claims": 0,
        "can_pre_system": False,
    }

    if open_claim is not None:
        payload["open_claim"] = {
            "id": open_claim.id,
            "claim_number": open_claim.claim_number,
            "status": open_claim.status,
            "received_at": open_claim.received_at.isoformat()
            if open_claim.received_at
            else None,
        }

    payload["previous_claims"] = int(
        db.execute(
            select(func.count(WarrantyClaim.id)).where(
                WarrantyClaim.device_id == device.id,
                WarrantyClaim.deleted_at.is_(None),
            )
        ).scalar_one()
        or 0
    )

    if device.status != "vendido":
        payload["can_pre_system"] = True
        payload["reason"] = (
            f"El equipo tiene estado '{device.status}' sin venta activa en el sistema. "
            "Si fue vendido antes de que estuviera el sistema, puedes recibirlo marcando 'Equipo vendido antes del sistema'."
        )
        return payload

    try:
        item, sale = _find_sale(db, device.id, None)
    except ApiError as exc:
        payload["can_pre_system"] = True
        payload["reason"] = f"{exc.message} Puedes recibirlo marcando 'Equipo vendido antes del sistema'."
        return payload

    person = db.get(Person, sale.person_id) if sale.person_id else None
    sale_local, expires_on, in_warranty = _warranty_window(db, store, sale, days)
    today = _business_date(db, store)

    payload.update(
        {
            "sale": {
                "id": sale.id,
                "receipt_number": sale.receipt_number,
                "created_at": sale.created_at.isoformat() if sale.created_at else None,
                "line_total": float(item.line_total or 0),
            },
            "person_id": person.id if person else None,
            "customer_name": f"{person.first_name} {person.last_name}".strip()
            if person
            else "Cliente sin documento",
            "sold_on": sale_local.isoformat(),
            "warranty_expires_on": expires_on.isoformat(),
            "days_left": (expires_on - today).days,
            "in_warranty": in_warranty,
            "reason": None
            if in_warranty
            else f"La garantía venció el {expires_on.strftime('%d/%m/%Y')}.",
        }
    )
    return payload


# ---------------------------------------------------------------------------
# Alta del reclamo
# ---------------------------------------------------------------------------
def _parse_responsible(data: dict[str, Any]) -> Optional[str]:
    raw = data.get("responsible")
    if raw in (None, ""):
        return None
    return validate_choice(str(raw), RESPONSIBLES, "Quién responde por el daño", "responsible")


def create_claim(db: Session, actor: User, data: dict[str, Any]) -> dict:
    is_pre_system = parse_bool(data.get("is_pre_system"), False)
    repair_type_id = parse_optional_int(data.get("repair_type_id"), "repair_type_id")
    repair_type = None
    if repair_type_id:
        repair_type = db.get(RepairType, repair_type_id)
        if repair_type is None or repair_type.deleted_at is not None:
            raise ApiError(
                "El tipo de reparación no existe.",
                422,
                {"repair_type_id": "Tipo no válido."},
            )

    fault = require_text(data, "reported_fault", "La falla reportada", 3, 300)
    notes = optional_text(data, "notes", "Las notas", 2000)
    responsible = _parse_responsible(data)

    if is_pre_system:
        raw_store_id = parse_optional_int(data.get("store_id"), "store_id", 1)
        store_id = resolve_store_for_actor(
            db, actor, raw_store_id, required=True, active=True
        )
        store = db.get(Store, store_id)
        if store is None:
            raise ApiError("La tienda no existe.", 409)

        device_id = parse_optional_int(data.get("device_id"), "device_id", 1)
        device: Optional[Device] = None
        clean_code: str = ""

        if device_id:
            device = _device_row(db, device_id)
            if actor.role != "superadministrador" and int(device.store_id) != int(
                actor.store_id or 0
            ):
                raise ApiError("No tienes acceso a este dispositivo.", 403)
        else:
            raw_code = str(data.get("imei") or data.get("code") or "").strip()
            if not raw_code:
                raise ApiError(
                    "Indica el IMEI o serial del equipo.",
                    422,
                    {"imei": "El equipo es obligatorio."},
                )
            clean_code = re.sub(r"\s+", "", raw_code)
            device = db.scalars(
                select(Device)
                .where(Device.imei == clean_code, Device.deleted_at.is_(None))
                .with_for_update()
            ).first()

        if device is not None:
            open_claim = _open_claim(db, device.id)
            if open_claim is not None:
                raise ApiError(
                    "El equipo ya tiene un reclamo de garantía abierto.",
                    409,
                    {
                        "device_id": f"Reclamo {open_claim.claim_number} en estado {open_claim.status}."
                    },
                )
            device.status = "en_stock"
            device.repair_pending = True
            if repair_type_id:
                device.repair_type_id = repair_type_id
        else:
            brand = require_text(data, "brand", "La marca del equipo", 2, 80)
            model = require_text(data, "model", "El modelo del equipo", 2, 120)
            color = optional_text(data, "color", "El color", 60)
            memory_gb = parse_optional_int(
                data.get("memory_gb"), "memory_gb", 1, 4096
            )
            category_id = parse_optional_int(data.get("category_id"), "category_id")
            if not category_id:
                phone_cat = db.scalars(
                    select(Category).where(
                        Category.deleted_at.is_(None),
                        Category.control_type == "serializado",
                        func.lower(Category.name).like("%telefono%"),
                    )
                ).first()
                category_id = phone_cat.id if phone_cat else 1

            cat = db.get(Category, category_id)
            if cat is None or cat.deleted_at is not None:
                raise ApiError(
                    "La categoría seleccionada no existe.",
                    422,
                    {"category_id": "No válida."},
                )

            purchase_price = to_money(
                data.get("purchase_price", 0), "El costo estimado"
            )
            device = Device(
                imei=clean_code,
                serial_number=clean_code,
                category_id=cat.id,
                brand=brand,
                model=model,
                color=color,
                memory_gb=memory_gb,
                condition="recibido",
                observations="Venta previa al sistema - Recibido en garantía",
                purchase_price=purchase_price,
                sale_price=Decimal("0"),
                store_id=store.id,
                status="en_stock",
                repair_pending=True,
                repair_type_id=repair_type_id,
                created_by=actor.id,
            )
            db.add(device)
            db.flush()
            code_service.assign_device_codes(db, device)
            db.flush()

        days = effective_warranty_days(db, store.id)
        override_days = parse_optional_int(
            data.get("warranty_days"), "warranty_days", 1, 3650
        )
        if override_days and actor.role != "vendedor":
            days = override_days
        today = _business_date(db, store)
        expires_on = today + timedelta(days=max(1, int(days)))
        in_warranty = True
        sale = None
        item = None

        person_id = parse_optional_int(data.get("person_id"), "person_id", 1)
        person = (
            purchase_service.resolve_customer(
                db, actor, int(store.id), {"person_id": person_id}
            )
            if person_id
            else None
        )
        customer_name = optional_text(data, "customer_name", "El nombre del cliente", 150)
        if not customer_name and person:
            customer_name = f"{person.first_name} {person.last_name}".strip()
        if not customer_name:
            raise ApiError(
                "Escribe el nombre del cliente que entrega el equipo.",
                422,
                {"customer_name": "El cliente es obligatorio."},
            )
    else:
        device = _resolve_device(db, actor, data)
        store = db.get(Store, device.store_id)
        if store is None:
            raise ApiError("La tienda del equipo no existe.", 409)

        if device.status != "vendido":
            raise ApiError(
                "El equipo no está registrado como vendido. Si fue vendido antes del sistema, marca la opción 'Equipo vendido antes del sistema'.",
                409,
                {"device_id": f"Estado actual: {device.status}."},
            )

        open_claim = _open_claim(db, device.id)
        if open_claim is not None:
            raise ApiError(
                "El equipo ya tiene un reclamo de garantía abierto.",
                409,
                {
                    "device_id": f"Reclamo {open_claim.claim_number} en estado {open_claim.status}."
                },
            )

        item, sale = _find_sale(
            db, device.id, parse_optional_int(data.get("sale_id"), "sale_id", 1)
        )

        days = effective_warranty_days(db, device.store_id)
        override_days = parse_optional_int(
            data.get("warranty_days"), "warranty_days", 1, 3650
        )
        if override_days and actor.role != "vendedor":
            days = override_days
        sold_on, expires_on, in_warranty = _warranty_window(db, store, sale, days)

        if not in_warranty and not parse_bool(data.get("allow_expired"), False):
            raise ApiError(
                f"La garantía de este equipo venció el {expires_on.strftime('%d/%m/%Y')}.",
                409,
                {
                    "warranty_expires_on": expires_on.isoformat(),
                    "sale_id": str(sale.id),
                },
            )
        if not in_warranty and actor.role == "vendedor":
            raise ApiError(
                "La garantía venció. Solo un administrador puede recibir el equipo "
                "fuera de vigencia.",
                409,
                {"allow_expired": "Requiere administrador."},
            )

        person_id = parse_optional_int(data.get("person_id"), "person_id", 1)
        if person_id and person_id != sale.person_id:
            person_id = purchase_service.resolve_customer(
                db, actor, int(device.store_id), {"person_id": person_id}
            ).id
        person_id = person_id or sale.person_id
        if person_id:
            person = db.get(Person, person_id)
            if person is None or person.deleted_at is not None:
                raise ApiError("El cliente no existe.", 404)
            default_name = f"{person.first_name} {person.last_name}".strip()
        else:
            person = None
            default_name = ""

        customer_name = optional_text(
            data, "customer_name", "El nombre del cliente", 150
        )
        customer_name = customer_name or default_name
        if not customer_name:
            raise ApiError(
                "Escribe el nombre del cliente que entrega el equipo.",
                422,
                {"customer_name": "El cliente es obligatorio."},
            )

    claim = WarrantyClaim(
        store_id=int(device.store_id),
        claim_number="TMP",
        sale_id=int(sale.id) if sale else None,
        sale_item_id=int(item.id) if item else None,
        device_id=int(device.id),
        person_id=person.id if person else None,
        customer_name=customer_name,
        reported_fault=fault,
        repair_type_id=repair_type_id,
        is_pre_system=is_pre_system,
        status="recibida",
        warranty_days=int(days),
        warranty_expires_on=expires_on,
        notes=notes,
        responsible=responsible,
        received_at=_now(),
        created_by=actor.id,
    )
    db.add(claim)
    db.flush()
    claim.claim_number = f"GAR-{store.code}-{claim.id:06d}"

    device.status = "en_stock"
    device.repair_pending = True
    if repair_type_id:
        device.repair_type_id = repair_type_id

    detail = (
        f"{device.brand} {device.model} · {serial_label(device.imei)} {device.imei}"
    )
    rt_desc = f" · Reparación: {repair_type.name}" if repair_type else ""
    event_desc = (
        f"Reclamo de garantía {claim.claim_number} ({'Venta previa' if is_pre_system else 'Sistema'}): {detail} · falla: {fault}{rt_desc}"
        + ("" if in_warranty else " · recibido fuera de vigencia")
    )
    _claim_event(
        db,
        device=device,
        claim=claim,
        actor=actor,
        description=event_desc,
        sale_id=sale.id if sale else None,
        metadata={
            "device_id": device.id,
            "status": "recibida",
            "is_pre_system": is_pre_system,
            "repair_type_id": repair_type_id,
            "in_warranty": in_warranty,
            "purchase_price": str(device.purchase_price or 0),
        },
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_warranty_claim",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={
            "claim_number": claim.claim_number,
            "device_id": device.id,
            "imei": device.imei,
            "sale_id": sale.id if sale else None,
            "is_pre_system": is_pre_system,
            "repair_type_id": repair_type_id,
            "in_warranty": in_warranty,
            "warranty_expires_on": expires_on.isoformat(),
        },
    )
    db.flush()
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


# ---------------------------------------------------------------------------
# Listados y resumen
# ---------------------------------------------------------------------------
def list_claims(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(WarrantyClaim).where(WarrantyClaim.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(WarrantyClaim.store_id == scope_store)
    if status == "abiertos":
        stmt = stmt.where(WarrantyClaim.status.in_(OPEN_STATUSES))
    elif status:
        stmt = stmt.where(WarrantyClaim.status == status)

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
        stmt = stmt.where(
            or_(
                func.lower(WarrantyClaim.claim_number).like(like),
                func.lower(WarrantyClaim.customer_name).like(like),
                func.lower(WarrantyClaim.reported_fault).like(like),
                WarrantyClaim.device_id.in_(device_match),
            )
        )

    claims = db.scalars(
        stmt.order_by(
            case((WarrantyClaim.status.in_(OPEN_STATUSES), 0), else_=1),
            WarrantyClaim.received_at.desc(),
            WarrantyClaim.id.desc(),
        ).limit(max(1, min(limit, 500)))
    ).all()
    return [_mask_claim(actor, serialize_warranty_claim(db, claim)) for claim in claims]


def get_summary(db: Session, actor: User, *, store_id: Optional[int] = None) -> dict:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(
        func.count(WarrantyClaim.id),
        func.coalesce(
            func.sum(
                case((WarrantyClaim.status.in_(OPEN_STATUSES), 1), else_=0)
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case((WarrantyClaim.status == "recibida", 1), else_=0)
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case((WarrantyClaim.status == "en_reparacion", 1), else_=0)
            ),
            0,
        ),
        func.coalesce(
            func.sum(case((WarrantyClaim.status == "lista", 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((WarrantyClaim.status == "entregado", 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((WarrantyClaim.status == "cambiado", 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((WarrantyClaim.status == "anulado", 1), else_=0)), 0
        ),
        func.coalesce(func.sum(WarrantyClaim.difference), 0),
        func.coalesce(func.sum(WarrantyClaim.charge_amount), 0),
    ).where(WarrantyClaim.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(WarrantyClaim.store_id == scope_store)

    (
        total,
        open_count,
        received,
        repairing,
        ready,
        delivered,
        exchanged,
        void,
        charged,
        customer_charged,
    ) = db.execute(stmt).one()

    return {
        "store_id": scope_store,
        "claim_count": int(total or 0),
        "open_count": int(open_count or 0),
        "recibida_count": int(received or 0),
        "en_reparacion_count": int(repairing or 0),
        "lista_count": int(ready or 0),
        "entregado_count": int(delivered or 0),
        "cambiado_count": int(exchanged or 0),
        "anulado_count": int(void or 0),
        "difference_charged": float(charged or 0),
        "customer_charged": float(customer_charged or 0),
    }


def get_claim(db: Session, actor: User, claim_id: int) -> dict:
    claim = _get_claim(db, claim_id)
    _assert_claim_access(actor, claim)
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


def update_claim(db: Session, actor: User, claim_id: int, data: dict[str, Any]) -> dict:
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)

    if "customer_name" in data:
        claim.customer_name = require_text(
            data, "customer_name", "El nombre del cliente", 2, 150
        )
    if "reported_fault" in data:
        claim.reported_fault = require_text(
            data, "reported_fault", "La falla reportada", 3, 300
        )
    if "notes" in data:
        claim.notes = optional_text(data, "notes", "Las notas", 2000)

    log_audit(
        db,
        user=actor,
        action="update_warranty_claim",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number},
    )
    db.flush()
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


# ---------------------------------------------------------------------------
# Cambios de estado
# ---------------------------------------------------------------------------
def _device_for_claim(db: Session, claim: WarrantyClaim) -> Device:
    return _device_row(db, int(claim.device_id))


def change_status(db: Session, actor: User, claim_id: int, data: dict[str, Any]) -> dict:
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)

    new_status = require_text(data, "status", "El nuevo estado", 3, 20)
    if new_status not in TRANSITIONS:
        raise ApiError("El estado de garantía no es válido.", 422, {"status": new_status})
    if new_status == "cambiado":
        raise ApiError(
            "El cambio por otro equipo se registra desde 'Cambiar por equipo'.",
            409,
            {"status": "Usa la acción de cambio."},
        )
    if new_status == "anulado":
        return cancel_claim(db, actor, claim_id, data)
    if new_status not in TRANSITIONS.get(claim.status, set()):
        raise ApiError(
            f"Un reclamo en estado {claim.status} no puede pasar a {new_status}.",
            409,
            {"status": f"Estado actual: {claim.status}."},
        )

    device = _device_for_claim(db, claim)
    notes = optional_text(data, "notes", "Las notas", 2000)
    now = _now()
    description = ""

    if new_status == "en_reparacion":
        if device.status != "en_stock":
            raise ApiError(
                "El equipo debe estar en el inventario para llevarlo a reparación.",
                409,
                {"device_id": f"Estado actual: {device.status}."},
            )
        device.repair_pending = True
        description = "Reclamo enviado a reparación."
    elif new_status == "lista":
        if device.status == "en_servicio":
            raise ApiError(
                "El equipo sigue en el servicio técnico. Primero devuelve la orden "
                "de mantenimiento.",
                409,
                {"device_id": "El equipo está en servicio."},
            )
        device.repair_pending = False
        description = "Reparación terminada; el equipo queda listo para entrega."
    else:  # entregado
        if device.status == "en_servicio":
            raise ApiError(
                "El equipo sigue en el servicio técnico; no se puede entregar.",
                409,
                {"device_id": "El equipo está en servicio."},
            )
        device.status = "vendido"
        device.repair_pending = False
        claim.resolved_at = claim.resolved_at or now
        claim.closed_at = now
        claim.outcome = claim.outcome or "reparado"
        description = "Equipo entregado al cliente: reclamo de garantía cerrado."

    if notes:
        claim.notes = (f"{claim.notes}\n{notes}" if claim.notes else notes)
    claim.status = new_status

    _claim_event(
        db,
        device=device,
        claim=claim,
        actor=actor,
        description=f"Garantía {claim.claim_number}: {description}",
        sale_id=claim.sale_id,
        metadata={"status": new_status},
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="change_warranty_status",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number, "status": new_status},
    )
    db.flush()
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


def cancel_claim(db: Session, actor: User, claim_id: int, data: dict[str, Any]) -> dict:
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)
    if claim.status in TERMINAL_STATUSES:
        raise ApiError(
            "Un reclamo cerrado no se puede anular.",
            409,
            {"status": f"Estado actual: {claim.status}."},
        )

    if _money(claim.charge_amount) > 0:
        raise ApiError(
            "Este reclamo tiene un cobro al cliente. Anula primero el cobro.",
            409,
            {"charge_amount": f"Cobrado: $ {_money_text(claim.charge_amount)}."},
        )

    if _money(claim.local_cost) > 0:
        raise ApiError(
            "Este reclamo tiene un costo pagado por el local. Anula primero ese costo.",
            409,
            {"local_cost": f"Costo: $ {_money_text(claim.local_cost)}."},
        )

    reason = require_text(data, "reason", "El motivo de la anulación", 3, 300)
    device = _device_for_claim(db, claim)
    now = _now()

    claim.status = "anulado"
    claim.outcome = "anulado"
    claim.resolved_at = claim.resolved_at or now
    claim.closed_at = now
    claim.notes = f"{claim.notes}\n[Anulado] {reason}" if claim.notes else f"[Anulado] {reason}"

    if device.status == "en_stock":
        device.status = "vendido"
        device.repair_pending = False

    _claim_event(
        db,
        device=device,
        claim=claim,
        actor=actor,
        description=f"Garantía {claim.claim_number} anulada. Motivo: {reason}",
        sale_id=claim.sale_id,
        metadata={"status": "anulado", "reason": reason},
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="cancel_warranty_claim",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number, "reason": reason},
    )
    db.flush()
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


# ---------------------------------------------------------------------------
# Cobro al cliente por daño que es en parte su responsabilidad
# ---------------------------------------------------------------------------
def charge_customer(db: Session, actor: User, claim_id: int, data: dict[str, Any]) -> dict:
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)
    if claim.status == "anulado":
        raise ApiError("El reclamo está anulado; no se puede cobrar.", 409)
    if _money(claim.charge_amount) > 0:
        raise ApiError(
            "Este reclamo ya tiene un cobro registrado.",
            409,
            {"charge_amount": f"Cobrado: $ {_money_text(claim.charge_amount)}."},
        )
    amount = to_money(data.get("amount"), "El valor a cobrar", minimum=0.01)
    reason = require_text(data, "reason", "El motivo del cobro", 3, 300)
    method = validate_choice(
        str(data.get("payment_method") or "efectivo"),
        PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )
    breakdown = _payment_breakdown(data, method=method, total=amount)
    store = db.get(Store, claim.store_id)
    cash_service.add_movements(
        db,
        actor,
        store,
        movement_type="ingreso",
        concept=f"Cobro en garantía {claim.claim_number} · {claim.customer_name}",
        method=method,
        breakdown=breakdown,
        total=amount,
        reference_type="warranty_charge",
        reference_id=claim.id,
    )
    claim.charge_amount = amount
    claim.charge_reason = reason
    claim.charge_payment_method = method
    claim.charge_payment_breakdown = breakdown
    claim.charged_at = _now()
    claim.charged_by = actor.id
    if claim.responsible is None:
        claim.responsible = "cliente"
    elif claim.responsible == "local":
        claim.responsible = "compartido"
    _claim_event(
        db,
        device=_device_for_claim(db, claim),
        claim=claim,
        actor=actor,
        description=(
            f"Garantía {claim.claim_number}: cobro al cliente por "
            f"$ {_money_text(amount)}. Motivo: {reason}"
        ),
        sale_id=claim.sale_id,
        metadata={"charge_amount": str(amount), "payment_method": method},
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="charge_warranty_customer",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number, "amount": str(amount), "reason": reason},
    )
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


def void_charge(db: Session, actor: User, claim_id: int) -> dict:
    """Quita un cobro mal registrado y devuelve la plata por el mismo medio."""
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)
    amount = _money(claim.charge_amount)
    if amount <= 0:
        raise ApiError("Este reclamo no tiene un cobro registrado.", 409)
    cash_service.add_movements(
        db,
        actor,
        db.get(Store, claim.store_id),
        movement_type="egreso",
        concept=f"Anulación cobro en garantía {claim.claim_number}",
        method=claim.charge_payment_method,
        breakdown=claim.charge_payment_breakdown,
        total=amount,
        reference_type="warranty_charge",
        reference_id=claim.id,
    )
    claim.charge_amount = Decimal("0")
    claim.charge_reason = None
    claim.charge_payment_method = None
    claim.charge_payment_breakdown = {}
    claim.charged_at = None
    claim.charged_by = None
    _claim_event(
        db,
        device=_device_for_claim(db, claim),
        claim=claim,
        actor=actor,
        description=f"Garantía {claim.claim_number}: se anuló el cobro de $ {_money_text(amount)}.",
        sale_id=claim.sale_id,
        metadata={"charge_voided": str(amount)},
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="void_warranty_charge",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number, "amount": str(amount)},
    )
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


def set_responsible(db: Session, actor: User, claim_id: int, data: dict[str, Any]) -> dict:
    """Define quién responde y, si vienen, registra el cobro y el costo del local."""
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)
    if claim.status == "anulado":
        raise ApiError("El reclamo está anulado.", 409)
    responsible = _parse_responsible(data)
    charge = data.get("charge") or None
    local_cost = data.get("local_cost") or None
    pays_client = responsible in ("cliente", "compartido")
    pays_store = responsible in ("local", "compartido")
    if not pays_client and (charge or _money(claim.charge_amount) > 0):
        raise ApiError(
            "Este reclamo tiene un cobro al cliente. Anula primero el cobro."
            if not charge
            else "Para cobrar, el cliente debe responder por el daño.",
            409,
        )
    if not pays_store and (local_cost or _money(claim.local_cost) > 0):
        raise ApiError(
            "Este reclamo tiene un costo pagado por el local. Anula primero ese costo."
            if not local_cost
            else "Para registrar el costo, el local debe responder por el daño.",
            409,
        )
    if responsible != claim.responsible:
        claim.responsible = responsible
        _claim_event(
            db,
            device=_device_for_claim(db, claim),
            claim=claim,
            actor=actor,
            description=f"Garantía {claim.claim_number}: "
            + RESPONSIBLE_TEXT.get(responsible, "queda por definir quién responde")
            + ".",
            sale_id=claim.sale_id,
            metadata={"responsible": responsible},
        )
        log_audit(
            db,
            user=actor,
            action="set_warranty_responsible",
            entity_type="warranty_claim",
            entity_id=claim.id,
            store_id=claim.store_id,
            details={"claim_number": claim.claim_number, "responsible": responsible},
        )
    db.flush()
    if charge:
        charge_customer(db, actor, claim_id, charge)
    if local_cost:
        _pay_local_cost(db, actor, claim, local_cost)
    db.flush()
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


def _local_cost_movement(db: Session, actor: User, claim: WarrantyClaim, kind: str, concept: str) -> None:
    cash_service.add_movements(
        db,
        actor,
        db.get(Store, claim.store_id),
        movement_type=kind,
        concept=f"{concept} {claim.claim_number}",
        method="efectivo",
        breakdown=None,
        total=_money(claim.local_cost),
        reference_type="warranty_cost",
        reference_id=claim.id,
    )


def _pay_local_cost(db: Session, actor: User, claim: WarrantyClaim, data: dict[str, Any]) -> None:
    if _money(claim.local_cost) > 0:
        raise ApiError("Este reclamo ya tiene registrado el costo del local.", 409)
    amount = to_money(data.get("amount"), "El costo del arreglo", minimum=0.01)
    source = validate_choice(
        str(data.get("cost_source") or "plante"),
        COST_SOURCES,
        "El origen del costo",
        "cost_source",
    )
    order_id = db.scalar(
        select(MaintenanceOrder.id)
        .where(
            MaintenanceOrder.device_id == claim.device_id,
            MaintenanceOrder.status == "devuelto",
            MaintenanceOrder.cost > 0,
            MaintenanceOrder.returned_at >= claim.received_at,
        )
        .limit(1)
    )
    if order_id is not None:
        raise ApiError(
            f"El costo de este arreglo ya se registró en el mantenimiento #{order_id}. "
            "No lo registres otra vez.",
            409,
            {"amount": "Ya registrado en Mantenimientos."},
        )
    claim.local_cost = amount
    claim.local_cost_source = source
    claim.local_cost_at = _now()
    claim.local_cost_by = actor.id
    if source == "caja":
        _local_cost_movement(db, actor, claim, "egreso", "Arreglo en garantía")
    _claim_event(
        db,
        device=_device_for_claim(db, claim),
        claim=claim,
        actor=actor,
        description=(
            f"Garantía {claim.claim_number}: el local pagó $ {_money_text(amount)} "
            f"del arreglo, descontado de {COST_SOURCE_TEXT[source]}."
        ),
        sale_id=claim.sale_id,
        metadata={"local_cost": str(amount), "cost_source": source},
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="pay_warranty_local_cost",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number, "amount": str(amount), "cost_source": source},
    )


def void_local_cost(db: Session, actor: User, claim_id: int) -> dict:
    """Quita un costo mal registrado y lo devuelve a la caja o al plante."""
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)
    amount = _money(claim.local_cost)
    source = claim.local_cost_source
    if amount <= 0:
        raise ApiError("Este reclamo no tiene un costo registrado.", 409)
    if source == "caja":
        _local_cost_movement(db, actor, claim, "ingreso", "Anulación arreglo en garantía")
    claim.local_cost = Decimal("0")
    claim.local_cost_source = None
    claim.local_cost_at = None
    claim.local_cost_by = None
    _claim_event(
        db,
        device=_device_for_claim(db, claim),
        claim=claim,
        actor=actor,
        description=(
            f"Garantía {claim.claim_number}: se anuló el costo de $ {_money_text(amount)} "
            f"y volvió a {COST_SOURCE_TEXT[source]}."
        ),
        sale_id=claim.sale_id,
        metadata={"local_cost_voided": str(amount), "cost_source": source},
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="void_warranty_local_cost",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={"claim_number": claim.claim_number, "amount": str(amount), "cost_source": source},
    )
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


def notify_charge(db: Session, claim: dict) -> None:
    from services import telegram_service as tg

    device = claim.get("device") or {}
    try:
        text = "\n".join(
            [
                f"💵 <b>Cobro en garantía</b> · {tg._e(claim.get('store_name'))}",
                f"Reclamo <b>{tg._e(claim['claim_number'])}</b>",
                f"Cliente: <b>{tg._e(claim['customer_name'])}</b>",
                f"Equipo: {tg._e(device.get('brand'))} {tg._e(device.get('model'))}",
                f"Valor: <b>{tg._money(claim['charge_amount'])}</b> · "
                + tg._breakdown_text(
                    claim["charge_payment_method"], claim["charge_payment_breakdown"]
                ),
                f"Motivo: {tg._e(claim['charge_reason'])}",
            ]
        )
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de cobro en garantía")
        return
    tg._notify(db, claim["store_id"], text)


# ---------------------------------------------------------------------------
# Cambio por un equipo del inventario
# ---------------------------------------------------------------------------
def replacement_options(
    db: Session, actor: User, claim_id: int, *, store_id: Optional[int] = None
) -> list[dict]:
    """Equipos disponibles para entregar, valorados a costo de compra."""
    claim = _get_claim(db, claim_id)
    _assert_claim_access(actor, claim)
    if claim.status in TERMINAL_STATUSES:
        raise ApiError(
            "El reclamo ya está cerrado; no se puede cambiar el equipo.",
            409,
            {"status": f"Estado actual: {claim.status}."},
        )

    received = db.get(Device, claim.device_id)
    credit = _money(received.purchase_price if received else 0)
    scope = int(store_id or claim.store_id)
    if actor.role != "superadministrador" and scope != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a datos de otra tienda.", 403)

    hide_costs = _is_cost_hidden(actor)
    rows = db.scalars(
        select(Device)
        .where(
            Device.store_id == scope,
            Device.status == "en_stock",
            Device.repair_pending.is_(False),
            Device.debt_pending.is_(False),
            Device.deleted_at.is_(None),
            Device.id != claim.device_id,
        )
        .order_by(Device.brand.asc(), Device.model.asc(), Device.id.desc())
        .limit(500)
    ).all()

    options = []
    for device in rows:
        difference = max(Decimal("0"), _money(device.purchase_price) - credit)
        options.append(
            {
                "id": device.id,
                "imei": device.imei,
                "serial_label": serial_label(device.imei),
                "brand": device.brand,
                "model": device.model,
                "title": f"{device.brand} {device.model}".strip(),
                "color": device.color,
                "memory_gb": device.memory_gb,
                "battery_percent": device.battery_percent,
                "condition": device.condition,
                "status": device.status,
                "store_id": device.store_id,
                "purchase_price": None if hide_costs else float(_money(device.purchase_price)),
                "difference": float(difference),
            }
        )
    return options


def exchange_device(db: Session, actor: User, claim_id: int, data: dict[str, Any]) -> dict:
    claim = _get_claim(db, claim_id, lock=True)
    _assert_claim_access(actor, claim)
    if claim.status in TERMINAL_STATUSES:
        raise ApiError(
            "El reclamo ya está cerrado; no se puede cambiar el equipo.",
            409,
            {"status": f"Estado actual: {claim.status}."},
        )

    received = _device_for_claim(db, claim)
    store = db.get(Store, claim.store_id)
    if store is None:
        raise ApiError("La tienda del reclamo no existe.", 409)

    replacement_id = parse_optional_int(
        data.get("replacement_device_id"), "replacement_device_id", 1
    )
    if not replacement_id:
        raise ApiError(
            "Selecciona el equipo del inventario que entregas.",
            422,
            {"replacement_device_id": "El equipo de reemplazo es obligatorio."},
        )
    if replacement_id == received.id:
        raise ApiError(
            "El equipo de reemplazo debe ser distinto del recibido.",
            422,
            {"replacement_device_id": "Es el mismo equipo."},
        )

    replacement = _device_row(db, replacement_id)
    if int(replacement.store_id) != int(claim.store_id):
        raise ApiError(
            "El equipo de reemplazo debe estar en la misma tienda del reclamo.",
            403,
            {"replacement_device_id": "Otra tienda."},
        )
    if replacement.status != "en_stock":
        raise ApiError(
            "Solo se pueden entregar equipos que estén en el inventario.",
            409,
            {"replacement_device_id": f"Estado actual: {replacement.status}."},
        )
    if replacement.repair_pending:
        raise ApiError(
            "El equipo de reemplazo tiene una reparación pendiente; entregándolo "
            "se traslada el problema al cliente.",
            409,
            {"replacement_device_id": "Está pendiente de reparación."},
        )
    if replacement.debt_pending:
        raise ApiError(
            "El costo del equipo de reemplazo está sin definir; resuelve primero "
            "su deuda pendiente en el módulo Deudas.",
            409,
            {"replacement_device_id": "Costo por definir."},
        )

    credit_override = data.get("credit_value")
    if credit_override not in (None, ""):
        credit = to_money(credit_override, "El valor reconocido del equipo recibido")
    else:
        credit = _money(received.purchase_price)

    exchange = _money(replacement.purchase_price)
    difference = max(Decimal("0"), exchange - credit)

    method: Optional[str] = None
    breakdown: dict = {}
    if difference > 0:
        method = validate_choice(
            str(data.get("payment_method") or ""),
            PAYMENT_METHODS,
            "El método de pago de la diferencia",
            "payment_method",
        )
        breakdown = _payment_breakdown(data, method=method, total=difference)
    elif data.get("payment_method") not in (None, ""):
        method = validate_choice(
            str(data.get("payment_method")),
            PAYMENT_METHODS,
            "El método de pago",
            "payment_method",
        )

    notes = optional_text(data, "notes", "Las notas", 2000)
    now = _now()

    claim.credit_value = credit
    claim.exchange_value = exchange
    claim.payment_method = method
    claim.payment_breakdown = breakdown
    claim.replacement_device_id = int(replacement.id)
    claim.status = "cambiado"
    claim.outcome = "cambiado"
    claim.resolved_at = claim.resolved_at or now
    claim.closed_at = now
    if notes:
        claim.notes = f"{claim.notes}\n{notes}" if claim.notes else notes

    cash_movement_id: Optional[int] = None
    cash_portion = _cash_portion(method or "", breakdown, difference) if difference > 0 else Decimal("0")
    if cash_portion > 0:
        movement = CashMovement(
            store_id=claim.store_id,
            user_id=actor.id,
            business_date=_business_date(db, store),
            movement_type="ingreso",
            concept=(
                f"Cambio garantía {claim.claim_number} · "
                f"{replacement.brand} {replacement.model}".strip()
            )[:200],
            amount=cash_portion,
            payment_method="efectivo",
            reference_type="warranty_claim",
            reference_id=claim.id,
        )
        db.add(movement)
        db.flush()
        cash_movement_id = movement.id
    claim.cash_movement_id = cash_movement_id

    # El recibido vuelve al inventario y queda pendiente de reparación;
    # el entregado sale del inventario como vendido.
    received.status = "en_stock"
    received.repair_pending = True
    if claim.repair_type_id:
        received.repair_type_id = claim.repair_type_id
    if credit > 0 and _money(received.purchase_price) == 0:
        received.purchase_price = credit

    replacement.status = "vendido"
    replacement.repair_pending = False
    replacement.repair_type_id = None

    credit_text = _money_text(credit)
    exchange_text = _money_text(exchange)
    difference_text = _money_text(difference)
    received_label = f"{received.brand} {received.model} · {serial_label(received.imei)} {received.imei}"
    replacement_label = f"{replacement.brand} {replacement.model} · {serial_label(replacement.imei)} {replacement.imei}"

    _claim_event(
        db,
        device=received,
        claim=claim,
        actor=actor,
        description=(
            f"Cambio de garantía {claim.claim_number}: se recibe {received_label} "
            f"(costo {credit_text}) y se entrega {replacement_label}. "
            f"El equipo recibido queda pendiente de reparación."
        ),
        sale_id=claim.sale_id,
        metadata={
            "status": "cambiado",
            "replacement_device_id": replacement.id,
            "credit_value": str(credit),
            "difference": str(difference),
        },
    )
    _claim_event(
        db,
        device=replacement,
        claim=claim,
        actor=actor,
        description=(
            f"Entregado por cambio de garantía {claim.claim_number} a "
            f"{claim.customer_name} · costo {exchange_text} · "
            f"diferencia cobrada {difference_text}"
        ),
        person_id=claim.person_id,
        metadata={
            "status": "cambiado",
            "received_device_id": received.id,
            "exchange_value": str(exchange),
            "difference": str(difference),
            "payment_method": method,
        },
    )
    db.flush()
    log_audit(
        db,
        user=actor,
        action="exchange_warranty_claim",
        entity_type="warranty_claim",
        entity_id=claim.id,
        store_id=claim.store_id,
        details={
            "claim_number": claim.claim_number,
            "received_device_id": received.id,
            "replacement_device_id": replacement.id,
            "credit_value": str(credit),
            "exchange_value": str(exchange),
            "difference": str(difference),
            "payment_method": method,
            "cash_movement_id": cash_movement_id,
        },
    )
    db.flush()
    return _mask_claim(actor, serialize_warranty_claim(db, claim))


# ---------------------------------------------------------------------------
# Ticket imprimible
# ---------------------------------------------------------------------------
def get_ticket_payload(
    db: Session,
    actor: User,
    claim_id: int,
    width_override: Optional[int] = None,
) -> dict:
    claim = _get_claim(db, claim_id)
    _assert_claim_access(actor, claim)

    store = db.get(Store, claim.store_id)
    if store is None:
        raise ApiError("La tienda del reclamo no existe.", 409)

    rows = db.scalars(
        select(Setting).where(
            or_(Setting.store_id == store.id, Setting.store_id.is_(None))
        ).order_by(Setting.store_id.asc().nulls_first())
    ).all()
    settings = {row.key: row.value for row in rows}

    width = parse_optional_int(
        settings.get("ticket_width_mm"), "ticket_width_mm", 58, 80
    ) or Config.TICKET_WIDTH_MM
    if width not in (58, 80):
        width = 80
    if width_override is not None:
        if width_override not in (58, 80):
            raise ApiError(
                "El ancho del ticket debe ser 58 u 80 mm.",
                422,
                {"width": "Solo se admite 58 u 80."},
            )
        width = width_override

    payload = _mask_claim(actor, serialize_warranty_claim(db, claim))
    received_at = claim.received_at or _now()
    if received_at.tzinfo is None:
        received_at = received_at.replace(tzinfo=timezone.utc)
    tz = _zone(store.timezone or Config.STORE_TIMEZONE)

    return {
        "claim": payload,
        "store": {
            "name": store.name,
            "code": store.code,
            "address": store.address,
            "phone": store.phone,
            "email": store.email,
        },
        "settings": settings,
        "ticket_width_mm": width,
        "warranty_text": settings.get("warranty_text", ""),
        "ticket_logo": settings.get("ticket_logo", ""),
        "legal_name": settings.get("ticket_legal_name", ""),
        "tax_id": settings.get("ticket_tax_id", ""),
        "currency": settings.get("currency", "COP"),
        "expires_display": claim.warranty_expires_on.strftime("%d/%m/%Y")
        if claim.warranty_expires_on
        else None,
        "received_local": received_at.astimezone(tz),
    }
