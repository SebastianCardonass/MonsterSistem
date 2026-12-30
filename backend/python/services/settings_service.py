"""Configuración editable de impresión y etiquetas.

Los valores se guardan en la tabla `settings`. Cada tienda puede sobrescribir
los valores globales; el superadministrador administra los globales.
"""

from __future__ import annotations

import base64
import binascii
from typing import Any, Optional

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from config import Config
from models import Setting, Store, User
from services.label_service import label_sizes
from services.store_service import resolve_store_for_actor
from utils.audit import log_audit
from utils.errors import ApiError
from utils.validations import optional_text, parse_optional_int

PRINT_KEYS = (
    "ticket_width_mm",
    "warranty_text",
    "warranty_days",
    "label_size",
    "ticket_logo",
    "ticket_legal_name",
    "ticket_tax_id",
    "ticket_tax_regime",
)
# Un no responsable de IVA que no está obligado a facturar no expide "factura de
# venta" (Res. DIAN 000165 de 2023, art. 8): su documento sale como recibo de garantía.
TAX_REGIMES = {
    "no_responsable": "No responsable de IVA",
    "responsable": "Responsable de IVA",
}
DEFAULT_TAX_REGIME = "no_responsable"
# Texto sugerido en Configuración. La duración se imprime encima, según los
# días de garantía, y la calidad frente al IVA va en el encabezado.
SUGGESTED_WARRANTY = (
    "Por funcionamiento del equipo; "
    "no cubre golpes, humedad, display, táctil ni inadecuada manipulación del usuario. "
    "El teléfono se entrega prendido, por lo tanto no tienen garantía teléfonos "
    "apagados o perdidos en blanco, ni por daños de manipulación de software. "
    "Revise bien su teléfono y accesorios ya que éstos no tienen garantía. "
    "EN NINGUNO DE LOS CASOS SE HACE DEVOLUCIÓN DE DINERO. "
    "NO se da garantía de IMEI duplicado."
)
# El navegador reduce el logo antes de enviarlo; se guarda como data URI.
MAX_LOGO_BYTES = 400 * 1024
_LOGO_SIGNATURES = {
    "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
    "data:image/jpeg;base64": b"\xff\xd8\xff",
}
MAX_WARRANTY = 1000
MAX_WARRANTY_DAYS = 3650


def _resolve_scope(
    db: Session, actor: User, store_id: Optional[int]
) -> Optional[int]:
    """Devuelve la tienda a editar; None solo para el alcance global."""
    if actor.role == "superadministrador" and store_id in (None, ""):
        return None
    return resolve_store_for_actor(db, actor, store_id)


def _setting_row(
    db: Session, store_id: Optional[int], key: str
) -> Optional[Setting]:
    stmt = select(Setting).where(Setting.key == key)
    if store_id is None:
        stmt = stmt.where(Setting.store_id.is_(None))
    else:
        stmt = stmt.where(
            or_(Setting.store_id == store_id, Setting.store_id.is_(None))
        ).order_by(Setting.store_id.desc().nulls_last())
    return db.scalars(stmt.limit(1)).first()


def effective_value(
    db: Session, store_id: Optional[int], key: str
) -> Optional[str]:
    row = _setting_row(db, store_id, key)
    return row.value if row else None


def effective_ticket_width(db: Session, store_id: Optional[int]) -> int:
    raw = effective_value(db, store_id, "ticket_width_mm")
    width = parse_optional_int(raw, "ticket_width_mm", 58, 80) or Config.TICKET_WIDTH_MM
    return width if width in (58, 80) else 80


def effective_warranty(db: Session, store_id: Optional[int]) -> str:
    return effective_value(db, store_id, "warranty_text") or ""


def effective_warranty_days(db: Session, store_id: Optional[int]) -> int:
    raw = effective_value(db, store_id, "warranty_days")
    days = parse_optional_int(raw, "warranty_days", 1, MAX_WARRANTY_DAYS)
    return days or Config.WARRANTY_DAYS


def tax_regime(value: Optional[str]) -> str:
    return value if value in TAX_REGIMES else DEFAULT_TAX_REGIME


def warranty_label(days: int) -> str:
    """Duración legible: 30 → "30 DÍAS", 180 → "6 MESES", 365 → "1 AÑO"."""
    if days % 365 == 0:
        years = days // 365
        return f"{years} AÑO" + ("S" if years > 1 else "")
    if days > 30 and days % 30 == 0:
        return f"{days // 30} MESES"
    return f"{days} DÍA" + ("S" if days > 1 else "")


def _upsert(
    db: Session,
    store_id: Optional[int],
    key: str,
    value: str,
    description: Optional[str] = None,
) -> None:
    stmt = select(Setting).where(Setting.key == key)
    if store_id is None:
        stmt = stmt.where(Setting.store_id.is_(None))
    else:
        stmt = stmt.where(Setting.store_id == store_id)
    row = db.scalars(stmt).first()
    if row is None:
        db.add(
            Setting(
                store_id=store_id,
                key=key,
                value=value,
                description=description,
            )
        )
    else:
        row.value = value
        if description:
            row.description = description
    db.flush()


def _delete_setting(db: Session, store_id: Optional[int], key: str) -> None:
    scope = (
        Setting.store_id.is_(None) if store_id is None else Setting.store_id == store_id
    )
    db.execute(delete(Setting).where(Setting.key == key, scope))
    db.flush()


def _valid_logo(value: Any) -> str:
    text = str(value).strip()
    prefix, _, encoded = text.partition(",")
    signature = _LOGO_SIGNATURES.get(prefix)
    # Base64 ocupa 4/3 del archivo: evita decodificar envíos enormes.
    if len(encoded) > MAX_LOGO_BYTES * 4 // 3 + 4:
        raise ApiError(
            "El logo pesa demasiado (máximo 400 KB).",
            413,
            {"ticket_logo": "Usa una imagen más liviana."},
        )
    try:
        data = base64.b64decode(encoded, validate=True) if signature else b""
    except (binascii.Error, ValueError):
        data = b""
    if not signature or not data.startswith(signature):
        raise ApiError(
            "El logo no es una imagen válida. Usa PNG o JPG.",
            422,
            {"ticket_logo": "Formato no soportado."},
        )
    return text


def _valid_label_size(code: Optional[str]) -> str:
    sizes = label_sizes()
    valid = {size["code"] for size in sizes}
    value = (code or "").strip()
    if value not in valid:
        raise ApiError(
            "El tamaño de etiqueta no es válido.",
            422,
            {"label_size": "Tamaños disponibles: " + ", ".join(sorted(valid)) + "."},
        )
    return value


def _sample_sale_id(db: Session, store_id: Optional[int]) -> Optional[int]:
    from models import Sale  # import local para evitar ciclos al iniciar

    stmt = select(Sale.id).where(Sale.status == "completada")
    if store_id is not None:
        stmt = stmt.where(Sale.store_id == store_id)
    return db.scalars(stmt.order_by(Sale.created_at.desc()).limit(1)).first()


def get_print_settings(
    db: Session, actor: User, store_id: Optional[int] = None
) -> dict[str, Any]:
    scope = _resolve_scope(db, actor, store_id)
    store = db.get(Store, scope) if scope is not None else None
    width = effective_ticket_width(db, scope)
    warranty = effective_warranty(db, scope)
    warranty_days = effective_warranty_days(db, scope)
    label_size = (
        effective_value(db, scope, "label_size")
        or label_sizes()[0]["code"]
    )
    if not any(size["code"] == label_size for size in label_sizes()):
        label_size = label_sizes()[0]["code"]
    logo_row = _setting_row(db, scope, "ticket_logo")
    return {
        "scope_store_id": scope,
        "scope_store_name": store.name if store else "Todas las tiendas",
        "is_global": scope is None,
        "ticket_width_mm": width,
        "warranty_text": warranty,
        "warranty_days": warranty_days,
        "ticket_logo": logo_row.value if logo_row else None,
        "ticket_logo_inherited": bool(logo_row and logo_row.store_id != scope),
        "ticket_legal_name": effective_value(db, scope, "ticket_legal_name") or "",
        "ticket_tax_id": effective_value(db, scope, "ticket_tax_id") or "",
        "ticket_tax_regime": tax_regime(
            effective_value(db, scope, "ticket_tax_regime")
        ),
        "label_size": label_size,
        "label_sizes": [
            {
                "code": size["code"],
                "label": size["label"],
                "width_mm": size["width_mm"],
                "height_mm": size["height_mm"],
            }
            for size in label_sizes()
        ],
        "sample_sale_id": _sample_sale_id(db, scope),
        "defaults": {
            "ticket_width_mm": Config.TICKET_WIDTH_MM,
            "warranty_text": SUGGESTED_WARRANTY,
            "warranty_days": Config.WARRANTY_DAYS,
            "label_size": label_sizes()[0]["code"],
        },
        "can_edit_global": actor.role == "superadministrador",
    }


def update_print_settings(
    db: Session,
    actor: User,
    data: dict[str, Any],
    store_id: Optional[int] = None,
) -> dict[str, Any]:
    scope = _resolve_scope(db, actor, store_id)
    changed: dict[str, Any] = {}

    if "ticket_width_mm" in data:
        width = parse_optional_int(
            data.get("ticket_width_mm"), "ticket_width_mm", 58, 80
        )
        if width not in (58, 80):
            raise ApiError(
                "El ancho del ticket debe ser 58 u 80 mm.",
                422,
                {"ticket_width_mm": "Solo se admite 58 u 80."},
            )
        _upsert(
            db,
            scope,
            "ticket_width_mm",
            str(width),
            "Ancho del ticket térmico (80 o 58 mm)",
        )
        changed["ticket_width_mm"] = width

    if "warranty_text" in data:
        warranty = optional_text(
            data, "warranty_text", "El texto de garantía", MAX_WARRANTY
        ) or ""
        _upsert(
            db,
            scope,
            "warranty_text",
            warranty,
            "Texto de garantía impreso en el ticket",
        )
        changed["warranty_text"] = warranty

    if "warranty_days" in data:
        days = parse_optional_int(
            data.get("warranty_days"), "warranty_days", 1, MAX_WARRANTY_DAYS
        )
        if not days:
            raise ApiError(
                "Los días de garantía deben estar entre 1 y 3650.",
                422,
                {"warranty_days": "Rango válido: 1 a 3650 días."},
            )
        _upsert(
            db,
            scope,
            "warranty_days",
            str(days),
            "Días de cobertura para reclamos de garantía",
        )
        changed["warranty_days"] = days

    for key, label, limit, description in (
        ("ticket_legal_name", "La razón social", 120, "Razón social impresa en el ticket"),
        ("ticket_tax_id", "El NIT", 40, "NIT o documento impreso en el ticket"),
    ):
        if key in data:
            text = optional_text(data, key, label, limit) or ""
            _upsert(db, scope, key, text, description)
            changed[key] = text

    if "ticket_tax_regime" in data:
        regime = str(data.get("ticket_tax_regime") or "")
        if regime not in TAX_REGIMES:
            raise ApiError(
                "La calidad frente al IVA no es válida.",
                422,
                {"ticket_tax_regime": "Elige responsable o no responsable de IVA."},
            )
        _upsert(
            db,
            scope,
            "ticket_tax_regime",
            regime,
            "Calidad frente al IVA impresa en el ticket",
        )
        changed["ticket_tax_regime"] = regime

    if "ticket_logo" in data:
        # En la auditoría queda el hecho, no la imagen.
        if data.get("ticket_logo"):
            _upsert(
                db,
                scope,
                "ticket_logo",
                _valid_logo(data["ticket_logo"]),
                "Logo del negocio impreso en el ticket",
            )
            changed["ticket_logo"] = "actualizado"
        else:
            _delete_setting(db, scope, "ticket_logo")
            changed["ticket_logo"] = "eliminado"

    if "label_size" in data:
        size = _valid_label_size(str(data.get("label_size") or ""))
        _upsert(
            db,
            scope,
            "label_size",
            size,
            "Tamaño de etiqueta predeterminado",
        )
        changed["label_size"] = size

    if not changed:
        raise ApiError(
            "No enviaste cambios de configuración.",
            422,
            {"settings": "Indica al menos un valor."},
        )

    log_audit(
        db,
        user=actor,
        action="update_settings",
        entity_type="settings",
        entity_id=scope,
        store_id=scope,
        details={"scope": scope, "changes": changed},
    )
    db.flush()
    return get_print_settings(db, actor, store_id)
