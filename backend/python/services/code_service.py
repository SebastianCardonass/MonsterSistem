"""Consecutivos automáticos de SKU y código de barras.

Los equipos y los productos comparten los contadores de ``code_sequences``.
El SKU usa un prefijo legible (EQ / PRD) y el código de barras es un EAN-13
numérico con dígito verificador, listo para la pistola o la etiqueta.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import CatalogProduct, CodeSequence, Device

SKU_PREFIX_BY_KIND = {"device": "EQ", "product": "PRD"}


def _next_number(db: Session, code_type: str) -> int:
    sequence = db.scalars(
        select(CodeSequence)
        .where(CodeSequence.code_type == code_type)
        .with_for_update()
    ).first()
    if sequence is None:
        sequence = CodeSequence(code_type=code_type, next_number=1)
        db.add(sequence)
        db.flush()
    number = int(sequence.next_number or 1)
    sequence.next_number = number + 1
    db.flush()
    return number


def _ean13_check_digit(base: str) -> str:
    total = 0
    for index, char in enumerate(base):
        digit = int(char)
        total += digit if index % 2 == 0 else digit * 3
    return str((10 - total % 10) % 10)


def next_barcode(db: Session) -> str:
    """Genera un EAN-13 numérico único (prefijo 200 + consecutivo)."""
    while True:
        number = _next_number(db, "barcode")
        base = f"200{number:09d}"[:12]
        candidate = base + _ean13_check_digit(base)
        exists = db.execute(
            select(CatalogProduct.id).where(CatalogProduct.barcode == candidate).limit(1)
        ).scalar_one_or_none()
        if exists is None:
            exists = db.execute(
                select(Device.id).where(Device.barcode == candidate).limit(1)
            ).scalar_one_or_none()
        if exists is None:
            return candidate


def next_sku(db: Session, kind: str = "device") -> str:
    prefix = SKU_PREFIX_BY_KIND.get(kind, "EQ")
    while True:
        number = _next_number(db, "sku")
        candidate = f"{prefix}-{number:06d}"
        device_exists = db.execute(
            select(Device.id).where(func.upper(Device.sku) == candidate).limit(1)
        ).scalar_one_or_none()
        product_exists = db.execute(
            select(CatalogProduct.id)
            .where(func.upper(CatalogProduct.sku) == candidate)
            .limit(1)
        ).scalar_one_or_none()
        if device_exists is None and product_exists is None:
            return candidate


def assign_device_codes(db: Session, device: Device) -> Device:
    """Completa SKU y código de barras si el equipo aún no los tiene."""
    if not device.sku:
        device.sku = next_sku(db, "device")
    if not device.barcode:
        device.barcode = next_barcode(db)
    return device


def assign_product_codes(db: Session, product: CatalogProduct) -> CatalogProduct:
    """Completa SKU y código de barras si el producto aún no los tiene."""
    if not product.sku:
        product.sku = next_sku(db, "product")
    if not product.barcode:
        product.barcode = next_barcode(db)
    return product
