"""Personas y compras de equipos usados."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional
import re

from sqlalchemy import Date, and_, func, or_, select
from sqlalchemy.orm import Session

from models import (
    CashMovement,
    Category,
    Debt,
    Device,
    DeviceEvent,
    Person,
    Purchase,
    PurchaseItem,
    Store,
    User,
)
from services.catalog_service import get_category
from services import code_service, device_photo_service
from services.device_identity import (
    assert_reactivable,
    category_kind,
    find_device_by_serial,
    reactivate_device,
    resolve_serial,
    serial_label,
)
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.permissions import has_permission
from utils.serializers import serialize_device, serialize_person, serialize_purchase
from utils.validations import (
    DEVICE_CONDITIONS,
    PAYMENT_METHODS,
    SIM_TYPES,
    optional_text,
    parse_bool,
    parse_device_warnings,
    parse_optional_int,
    require_int,
    require_text,
    to_decimal,
    to_money,
    validate_cedula,
    validate_choice,
    validate_document_type,
    validate_email,
    validate_phone,
)


def _parse_screen(value: Any) -> Optional[Decimal]:
    if value in (None, ""):
        return None
    number = to_decimal(value, "La pantalla", minimum=0.1)
    if number > 40:
        raise ApiError(
            "El tamaño de pantalla no es válido.",
            422,
            {"screen_inches": "Usa un valor entre 0.1 y 40 pulgadas."},
        )
    return Decimal(str(number))


# ---------------------------------------------------------------------------
# Personas
#
# Cada cliente pertenece a una tienda (people.store_id): la misma cédula puede
# estar en varias tiendas y son fichas distintas. Los proveedores guardados no
# tienen tienda y los ven todas.
# ---------------------------------------------------------------------------
def _shared_supplier():
    return and_(Person.store_id.is_(None), Person.is_supplier.is_(True))


def visible_in_store(store_id: int):
    """Condición SQL: clientes de la tienda y proveedores compartidos."""
    return or_(Person.store_id == store_id, _shared_supplier())


def list_people(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    search: Optional[str] = None,
    limit: int = 100,
    is_supplier: Optional[bool] = None,
    is_customer: Optional[bool] = None,
) -> list[Person]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = select(Person).where(Person.deleted_at.is_(None))
    if scope_store is not None:
        stmt = stmt.where(visible_in_store(scope_store))
        if not is_supplier:
            # Un proveedor que también es cliente aquí sale una sola vez.
            own_documents = select(Person.document_number).where(
                Person.store_id == scope_store, Person.deleted_at.is_(None)
            )
            stmt = stmt.where(
                or_(
                    Person.store_id.is_not(None),
                    Person.document_number.not_in(own_documents),
                )
            )
    if is_supplier is not None:
        stmt = stmt.where(Person.is_supplier == is_supplier)
    if is_customer is not None:
        stmt = stmt.where(Person.is_customer == is_customer)
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Person.first_name).like(like),
                func.lower(Person.last_name).like(like),
                Person.document_number.like(f"%{search.strip()}%"),
                func.lower(func.coalesce(Person.email, "")).like(like),
                func.coalesce(Person.phone, "").like(f"%{search.strip()}%"),
            )
        )
    return list(
        db.scalars(
            stmt.order_by(Person.first_name, Person.last_name).limit(max(1, min(limit, 500)))
        )
    )


def get_person(db: Session, person_id: int) -> Person:
    person = db.get(Person, person_id)
    if person is None or person.deleted_at is not None:
        raise ApiError("La persona no existe.", 404)
    return person


def get_person_for_actor(db: Session, actor: User, person_id: int) -> Person:
    """Ficha que el usuario puede abrir: de su tienda o proveedor compartido."""
    person = get_person(db, person_id)
    if actor.role != "superadministrador":
        shared = person.store_id is None and person.is_supplier
        if not shared and person.store_id != actor.store_id:
            raise ApiError("La persona no existe.", 404)
    return person


def person_in_store(db: Session, person_id: int, store_id: int) -> Person:
    """La persona, si es de la tienda o es un proveedor compartido."""
    person = get_person(db, person_id)
    shared = person.store_id is None and person.is_supplier
    if not shared and person.store_id != store_id:
        raise ApiError(
            "Ese cliente está registrado en otra tienda. Regístralo en esta tienda.",
            422,
            {"person_id": "El cliente es de otra tienda."},
        )
    return person


def _own_person(db: Session, store_id: int, document_number: str) -> Optional[Person]:
    return db.scalars(
        select(Person).where(
            Person.document_number == document_number,
            Person.store_id == store_id,
            Person.deleted_at.is_(None),
        )
    ).first()


def _as_customer(db: Session, actor: User, store_id: int, person: Person) -> Person:
    """Ficha de cliente propia de la tienda a partir de un proveedor compartido."""
    if person.store_id is not None:
        return person
    own = _own_person(db, store_id, person.document_number)
    if own is not None:
        return own
    return _add_person(
        db,
        actor,
        store_id,
        {
            "document_type": person.document_type,
            "document_number": person.document_number,
            "first_name": person.first_name,
            "last_name": person.last_name,
            "email": person.email,
            "phone": person.phone,
            "address": person.address,
            "is_supplier": False,
            "is_customer": True,
        },
    )


def resolve_customer(
    db: Session, actor: User, store_id: int, data: dict[str, Any], label: str = "El cliente"
) -> Person:
    """Cliente de la tienda por id o por documento; si es nuevo, lo registra en ella."""
    if data.get("person_id") not in (None, ""):
        person = person_in_store(db, require_int(data, "person_id", label), store_id)
        return _as_customer(db, actor, store_id, person)

    nested = data.get("person")
    person_data = dict(nested if isinstance(nested, dict) else data)
    document_number = validate_cedula(str(person_data.get("document_number", "")))
    existing = _own_person(db, store_id, document_number)
    if existing is not None:
        return existing
    person_data.update(store_id=store_id, is_supplier=False, is_customer=True)
    return create_person(db, actor, person_data)


def _assert_unique_document(
    db: Session,
    document_number: str,
    store_id: Optional[int],
    exclude_id: Optional[int] = None,
) -> None:
    stmt = select(Person.id).where(
        Person.document_number == document_number,
        Person.store_id.is_(None) if store_id is None else Person.store_id == store_id,
        Person.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(Person.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ApiError(
            "Ya existe una persona con ese número de documento."
            if store_id is None
            else "Esta tienda ya tiene una persona con ese número de documento.",
            409,
            {"document_number": "Documento ya registrado."},
        )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _person_fields(db: Session, data: dict[str, Any], *, partial: bool = False) -> dict:
    fields: dict[str, Any] = {}
    if not partial or "document_type" in data:
        fields["document_type"] = validate_document_type(str(data.get("document_type", "CC")))
    if not partial or "document_number" in data:
        document_number = validate_cedula(str(data.get("document_number", "")))
        fields["document_number"] = document_number
    if not partial or "first_name" in data or "name" in data or "full_name" in data:
        raw_first = str(data.get("first_name") or data.get("name") or data.get("full_name") or "").strip()
        raw_last = str(data.get("last_name") or "").strip()
        if not raw_last and " " in raw_first:
            parts = raw_first.rsplit(" ", 1)
            raw_first = parts[0]
            raw_last = parts[1]
        if not raw_first:
            raise ApiError(
                "El nombre o razón social es obligatorio.",
                422,
                {"first_name": "El nombre es obligatorio."},
            )
        fields["first_name"] = raw_first[:100]
        fields["last_name"] = raw_last[:100] if raw_last else ""
    elif "last_name" in data:
        fields["last_name"] = str(data.get("last_name") or "").strip()[:100]
    if not partial or "email" in data:
        email = optional_text(data, "email", "El correo", 150)
        fields["email"] = validate_email(email) if email else None
    if not partial or "phone" in data:
        fields["phone"] = validate_phone(optional_text(data, "phone", "El teléfono", 30))
    if not partial or "address" in data:
        fields["address"] = optional_text(data, "address", "La dirección", 200)
    if not partial or "notes" in data:
        fields["notes"] = optional_text(data, "notes", "Las notas", 2000)
    if "is_supplier" in data:
        fields["is_supplier"] = bool(data["is_supplier"])
    elif not partial:
        fields["is_supplier"] = False
    if "is_customer" in data:
        fields["is_customer"] = bool(data["is_customer"])
    elif not partial:
        fields["is_customer"] = True
    return fields


def create_person(db: Session, actor: User, data: dict[str, Any]) -> Person:
    fields = _person_fields(db, data)
    store_id = None
    if not fields["is_supplier"]:
        store_id = resolve_store_for_actor(db, actor, data.get("store_id"), required=True)
    return _add_person(db, actor, store_id, fields)


def _add_person(
    db: Session, actor: User, store_id: Optional[int], fields: dict[str, Any]
) -> Person:
    _assert_unique_document(db, fields["document_number"], store_id)
    person = Person(store_id=store_id, **fields)
    db.add(person)
    db.flush()
    log_audit(
        db,
        user=actor,
        action="create_person",
        entity_type="person",
        entity_id=person.id,
        store_id=store_id,
        details={"document_number": person.document_number},
    )
    return person


def update_person(db: Session, actor: User, person: Person, data: dict[str, Any]) -> Person:
    fields = _person_fields(db, data, partial=True)
    if "document_number" in fields:
        _assert_unique_document(
            db, fields["document_number"], person.store_id, exclude_id=person.id
        )
    for key, value in fields.items():
        setattr(person, key, value)
    log_audit(
        db,
        user=actor,
        action="update_person",
        entity_type="person",
        entity_id=person.id,
        details={"document_number": person.document_number},
    )
    return person


def delete_person(db: Session, actor: User, person: Person) -> None:
    active_debts = db.scalar(
        select(func.count(Debt.id)).where(
            Debt.creditor_person_id == person.id,
            Debt.deleted_at.is_(None),
            Debt.balance > 0,
        )
    )
    if active_debts:
        raise ApiError(
            "No se puede eliminar el proveedor porque tiene deudas pendientes con saldo por pagar.",
            409,
        )
    person.deleted_at = _now()
    log_audit(
        db,
        user=actor,
        action="delete_person",
        entity_type="person",
        entity_id=person.id,
        details={"document_number": person.document_number},
    )


def _resolve_seller(db: Session, actor: User, store_id: int, data: dict[str, Any]) -> Person:
    """Quien vende el usado. Un proveedor compartido se usa tal cual."""
    if data.get("person_id") not in (None, ""):
        return person_in_store(db, require_int(data, "person_id", "La persona"), store_id)
    nested = data.get("person")
    document = (nested if isinstance(nested, dict) else data).get("document_number")
    document_number = validate_cedula(str(document or ""))
    supplier = db.scalars(
        select(Person).where(
            _shared_supplier(),
            Person.document_number == document_number,
            Person.deleted_at.is_(None),
        )
    ).first()
    if supplier is not None and _own_person(db, store_id, document_number) is None:
        return supplier
    return resolve_customer(db, actor, store_id, data, "La persona")


# ---------------------------------------------------------------------------
# Compras de usados
# ---------------------------------------------------------------------------
def _business_date(db: Session, store: Store) -> date:
    """Fecha comercial de la tienda (zona horaria configurada)."""
    return db.execute(
        select(func.timezone(store.timezone, func.now()).cast(Date))
    ).scalar_one()


def _assert_used_category(db: Session, category_id: int) -> Category:
    category = get_category(db, category_id)
    if not category.is_active:
        raise ApiError(
            "La categoría seleccionada está inactiva.",
            422,
            {"category_id": "Categoría inactiva."},
        )
    if category.control_type != "serializado":
        raise ApiError(
            "Los equipos usados deben pertenecer a una categoría serializada.",
            422,
            {"category_id": "Categoría no serializada."},
        )
    if not category.allows_used:
        raise ApiError(
            f"La categoría «{category.name}» no permite equipos usados.",
            422,
            {"category_id": "Categoría no habilitada para usados."},
        )
    return category


def _normalize_items(data: dict[str, Any]) -> list[dict]:
    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ApiError(
            "Agrega al menos un equipo a la compra.",
            422,
            {"items": "La compra debe tener al menos un equipo."},
        )
    if len(raw_items) > 50:
        raise ApiError(
            "Una compra no puede tener más de 50 equipos.",
            422,
            {"items": "Máximo 50 equipos por compra."},
        )
    items = []
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            raise ApiError(
                f"El equipo #{index} no tiene datos válidos.",
                422,
                {"items": f"Revisa el equipo #{index}."},
            )
        items.append(raw)
    return items


def create_used_purchase(db: Session, actor: User, data: dict[str, Any]) -> dict:
    store_id = resolve_store_for_actor(
        db,
        actor,
        data.get("store_id"),
        required=True,
        active=True,
    )
    store = db.get(Store, store_id)
    person = _resolve_seller(db, actor, store_id, data)
    payment_method = validate_choice(
        str(data.get("payment_method", "efectivo")),
        PAYMENT_METHODS,
        "El método de pago",
        "payment_method",
    )
    notes = optional_text(data, "notes", "Las notas", 2000)
    items = _normalize_items(data)
    allow_debt = has_permission(actor, "debts")

    prepared: list[dict[str, Any]] = []
    total = Decimal("0")
    debt_total = Decimal("0")
    seen_imeis: set[str] = set()
    for index, raw in enumerate(items, start=1):
        category = _assert_used_category(
            db,
            require_int(raw, "category_id", f"La categoría del equipo #{index}"),
        )
        imei = resolve_serial(db, category, raw.get("imei"), reserved=seen_imeis)
        if imei in seen_imeis:
            raise ApiError(
                f"El {serial_label(imei).lower()} {imei} está repetido en la compra.",
                422,
                {"items": f"Código repetido en el equipo #{index}."},
            )
        seen_imeis.add(imei)
        existing = find_device_by_serial(db, imei)
        if existing is not None:
            assert_reactivable(actor, existing, store_id)
        brand = require_text(raw, "brand", f"La marca del equipo #{index}", 2, 80)
        model = require_text(raw, "model", f"El modelo del equipo #{index}", 2, 120)
        color = optional_text(raw, "color", f"El color del equipo #{index}", 60)
        observations = optional_text(
            raw, "observations", f"Las observaciones del equipo #{index}", 2000
        )
        memory_gb = parse_optional_int(raw.get("memory_gb"), "memory_gb", 1, 4096)
        battery_percent = parse_optional_int(
            raw.get("battery_percent"), "battery_percent", 0, 100
        )
        condition = validate_choice(
            str(raw.get("condition", "recibido")),
            DEVICE_CONDITIONS,
            f"La condición del equipo #{index}",
            "condition",
        )
        repair_pending = parse_bool(raw.get("repair_pending"), False)
        raw_serial = re.sub(r"\s+", "", str(raw.get("imei") or ""))
        serial_number = optional_text(raw, "serial_number", "El serial", 120)
        if not serial_number and category_kind(category) == "laptop" and raw_serial:
            serial_number = raw_serial[:120]
        processor = optional_text(raw, "processor", "El procesador", 120)
        ram_gb = parse_optional_int(raw.get("ram_gb"), "ram_gb", 1, 4096)
        storage_gb = parse_optional_int(raw.get("storage_gb"), "storage_gb", 1, 100000)
        screen_inches = _parse_screen(raw.get("screen_inches"))
        sim_type = None
        if raw.get("sim_type") not in (None, "") and category_kind(category) == "phone":
            sim_type = validate_choice(
                str(raw.get("sim_type")),
                SIM_TYPES,
                f"El tipo de SIM del equipo #{index}",
                "sim_type",
            )
        warnings = (
            parse_device_warnings(raw.get("warnings"), "items")
            if category_kind(category) == "phone"
            else []
        )
        purchase_price = to_money(
            raw.get("purchase_price"), f"El costo del equipo #{index}"
        )
        sale_price = to_money(raw.get("sale_price", 0), f"El precio de venta del equipo #{index}")
        if purchase_price <= 0:
            raise ApiError(
                f"El costo del equipo #{index} debe ser mayor que cero.",
                422,
                {"items": "Costo inválido."},
            )
        debt_amount = Decimal("0")
        if allow_debt and raw.get("debt_amount") not in (None, ""):
            debt_amount = to_money(
                raw.get("debt_amount"),
                f"La deuda del equipo #{index}",
            )
        if debt_amount > purchase_price:
            raise ApiError(
                f"La deuda del equipo #{index} no puede superar su costo.",
                422,
                {"items": "Deuda mayor que el costo del equipo."},
            )
        total += purchase_price
        debt_total += debt_amount
        prepared.append(
            {
                "category": category,
                "imei": imei,
                "existing": existing,
                "brand": brand,
                "model": model,
                "color": color,
                "observations": observations,
                "memory_gb": memory_gb,
                "battery_percent": battery_percent,
                "condition": condition,
                "repair_pending": repair_pending,
                "sim_type": sim_type,
                "warnings": warnings,
                "serial_number": serial_number,
                "processor": processor,
                "ram_gb": ram_gb,
                "storage_gb": storage_gb,
                "screen_inches": screen_inches,
                "purchase_price": purchase_price,
                "sale_price": sale_price,
                "debt_amount": debt_amount,
            }
        )

    purchase = Purchase(
        store_id=store_id,
        purchase_type="usado",
        person_id=person.id,
        user_id=actor.id,
        total=total,
        payment_method=payment_method,
        notes=notes,
    )
    db.add(purchase)
    db.flush()

    buyer = f"{person.first_name} {person.last_name}".strip()
    for prepared_item in prepared:
        category: Category = prepared_item["category"]
        fields = {
            "category_id": category.id,
            "brand": prepared_item["brand"],
            "model": prepared_item["model"],
            "color": prepared_item["color"],
            "memory_gb": prepared_item["memory_gb"],
            "battery_percent": prepared_item["battery_percent"],
            "condition": prepared_item["condition"],
            "observations": prepared_item["observations"],
            "purchase_price": prepared_item["purchase_price"],
            "sale_price": prepared_item["sale_price"],
            "repair_pending": prepared_item["repair_pending"],
            "sim_type": prepared_item["sim_type"],
            "warnings": prepared_item["warnings"],
            "serial_number": prepared_item["serial_number"],
            "processor": prepared_item["processor"],
            "ram_gb": prepared_item["ram_gb"],
            "storage_gb": prepared_item["storage_gb"],
            "screen_inches": prepared_item["screen_inches"],
        }
        existing: Optional[Device] = prepared_item["existing"]
        if existing is not None:
            device = existing
            reactivate_device(
                db,
                actor,
                device,
                store_id=store_id,
                fields=fields,
                source="used_purchase",
                person_id=person.id,
                purchase_id=purchase.id,
                description=f"Recompra de usado a {buyer}: {device.brand} {device.model}",
            )
            code_service.assign_device_codes(db, device)
            db.flush()
        else:
            device = Device(
                imei=prepared_item["imei"],
                store_id=store_id,
                status="en_stock",
                created_by=actor.id,
                **fields,
            )
            device_photo_service.request_photos(device)
            db.add(device)
            db.flush()
            code_service.assign_device_codes(db, device)
            db.flush()
        serial = f"{serial_label(device.imei)} {device.imei}"
        db.add(
            PurchaseItem(
                purchase_id=purchase.id,
                device_id=device.id,
                description=f"{device.brand} {device.model} · {serial}",
                quantity=1,
                unit_cost=prepared_item["purchase_price"],
                subtotal=prepared_item["purchase_price"],
            )
        )
        db.add(
            DeviceEvent(
                device_id=device.id,
                store_id=store_id,
                user_id=actor.id,
                person_id=person.id,
                event_type="compra",
                description=f"Compra de usado a {buyer}"
                + (" · reingreso de equipo vendido" if existing is not None else ""),
                purchase_id=purchase.id,
                event_metadata={
                    "purchase_id": purchase.id,
                    "unit_cost": str(prepared_item["purchase_price"]),
                    "payment_method": payment_method,
                    "repair_pending": prepared_item["repair_pending"],
                    "debt_amount": str(prepared_item["debt_amount"]),
                    "reentry": existing is not None,
                },
            )
        )
        if prepared_item["debt_amount"] > 0:
            db.add(
                Debt(
                    store_id=store_id,
                    device_id=device.id,
                    purchase_id=purchase.id,
                    creditor_person_id=person.id,
                    creditor_name=buyer,
                    description=f"{device.brand} {device.model} · {serial}",
                    total_amount=prepared_item["debt_amount"],
                    notes=f"Deuda de la compra de usados #{purchase.id}",
                    created_by=actor.id,
                )
            )

    cash_total = total - debt_total
    if payment_method == "efectivo" and cash_total > 0:
        db.add(
            CashMovement(
                store_id=store_id,
                user_id=actor.id,
                business_date=_business_date(db, store),
                movement_type="egreso",
                concept=f"Compra de usados #{purchase.id}",
                amount=cash_total,
                payment_method="efectivo",
                reference_type="purchase",
                reference_id=purchase.id,
            )
        )

    # La sesión trabaja con autoflush=False: forzamos el flush para que los
    # ítems recién creados aparezcan en la serialización de la respuesta.
    db.flush()

    log_audit(
        db,
        user=actor,
        action="create_used_purchase",
        entity_type="purchase",
        entity_id=purchase.id,
        store_id=store_id,
        details={
            "person_id": person.id,
            "items": len(prepared),
            "total": str(total),
            "debt_total": str(debt_total),
            "cash_total": str(cash_total),
            "payment_method": payment_method,
        },
    )
    return serialize_purchase(db, purchase, include_items=True)


def list_used_purchases(
    db: Session,
    actor: User,
    *,
    store_id: Optional[int] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> list[dict]:
    scope_store = resolve_store_for_actor(db, actor, store_id)
    stmt = (
        select(Purchase)
        .where(
            Purchase.purchase_type == "usado",
            Purchase.deleted_at.is_(None),
        )
    )
    if scope_store is not None:
        stmt = stmt.where(Purchase.store_id == scope_store)
    if search:
        value = search.strip()
        like = f"%{value.lower()}%"
        person_match = select(Person.id).where(
            or_(
                func.lower(Person.first_name).like(like),
                func.lower(Person.last_name).like(like),
                Person.document_number.like(f"%{value}%"),
            )
        )
        device_match = select(PurchaseItem.purchase_id).join(
            Device, Device.id == PurchaseItem.device_id
        ).where(Device.imei.like(f"%{value}%"))
        stmt = stmt.where(
            or_(
                Purchase.person_id.in_(person_match),
                Purchase.id.in_(device_match),
            )
        )
    purchases = db.scalars(
        stmt.order_by(Purchase.created_at.desc(), Purchase.id.desc()).limit(max(1, min(limit, 300)))
    ).all()
    return [serialize_purchase(db, purchase, include_items=True) for purchase in purchases]


def get_used_purchase(db: Session, actor: User, purchase_id: int) -> dict:
    purchase = db.get(Purchase, purchase_id)
    if (
        purchase is None
        or purchase.deleted_at is not None
        or purchase.purchase_type != "usado"
    ):
        raise ApiError("La compra no existe.", 404)
    if actor.role != "superadministrador" and int(purchase.store_id) != int(actor.store_id or 0):
        raise ApiError("No tienes acceso a esta compra.", 403)
    return serialize_purchase(db, purchase, include_items=True)
