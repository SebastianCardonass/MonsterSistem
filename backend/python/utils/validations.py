"""Validaciones compartidas. Siempre se ejecutan en el backend."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Optional

from flask import request

from utils.errors import ApiError

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
STORE_CODE_RE = re.compile(r"^[A-Z0-9]{2,10}$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,30}$")
SKU_RE = re.compile(r"^[A-Z0-9][A-Z0-9._\-]{1,59}$")
BARCODE_RE = re.compile(r"^[A-Za-z0-9._\-]{4,60}$")
ROLES = ("superadministrador", "administrador", "vendedor")
DOCUMENT_TYPES = ("CC", "CE", "NIT", "PAS")
CATEGORY_CONTROL_TYPES = ("serializado", "por_cantidad")
DEVICE_CONDITIONS = ("nuevo", "exhibicion", "recibido")
SIM_TYPES = ("fisica", "digital")
# Avisos que muestra el sistema del teléfono (piezas no originales o fallas).
DEVICE_WARNINGS = ("camara", "pantalla", "bateria", "face_id")
DEVICE_WARNING_LABELS = {
    "camara": "Aviso de cámara",
    "pantalla": "Aviso de pantalla",
    "bateria": "Aviso de batería",
    "face_id": "Aviso de Face ID",
}
DEVICE_STATUSES = ("en_stock", "apartado", "en_servicio", "prestado", "vendido")
PAYMENT_METHODS = ("efectivo", "transferencia", "tarjeta", "mixto")
PURCHASE_TYPES = ("usado", "mercancia")


def get_json_object() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("El cuerpo de la solicitud debe ser un JSON válido.", 400)
    return data


def require_text(
    data: dict,
    field: str,
    label: str,
    min_length: int = 1,
    max_length: int = 255,
) -> str:
    value = data.get(field)
    if value is None:
        raise ApiError(f"{label} es obligatorio.", 422, {field: f"{label} es obligatorio."})
    text = str(value).strip()
    if len(text) < min_length:
        raise ApiError(
            f"{label} debe tener al menos {min_length} caracteres.",
            422,
            {field: f"Mínimo {min_length} caracteres."},
        )
    if len(text) > max_length:
        raise ApiError(
            f"{label} no puede superar {max_length} caracteres.",
            422,
            {field: f"Máximo {max_length} caracteres."},
        )
    return text


def optional_text(
    data: dict,
    field: str,
    label: str,
    max_length: int = 255,
) -> Optional[str]:
    value = data.get(field)
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    if len(text) > max_length:
        raise ApiError(
            f"{label} no puede superar {max_length} caracteres.",
            422,
            {field: f"Máximo {max_length} caracteres."},
        )
    return text


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_email(email: str, field: str = "email") -> str:
    email = normalize_email(email)
    if not EMAIL_RE.match(email):
        raise ApiError(
            "El correo electrónico no es válido.",
            422,
            {field: "Escribe un correo válido, por ejemplo nombre@dominio.com."},
        )
    if len(email) > 150:
        raise ApiError("El correo electrónico es demasiado largo.", 422, {field: "Máximo 150 caracteres."})
    return email


def validate_password(password: str, field: str = "password") -> str:
    if not password:
        raise ApiError("La contraseña es obligatoria.", 422, {field: "La contraseña es obligatoria."})
    if len(password) < 10:
        raise ApiError(
            "La contraseña debe tener al menos 10 caracteres.",
            422,
            {field: "Mínimo 10 caracteres."},
        )
    if len(password.encode("utf-8")) > 72:
        raise ApiError(
            "La contraseña no puede superar 72 bytes.",
            422,
            {field: "Usa una contraseña más corta."},
        )
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        raise ApiError(
            "La contraseña debe incluir al menos una letra y un número.",
            422,
            {field: "Incluye letras y números."},
        )
    return password


def validate_phone(phone: Optional[str], field: str = "phone") -> Optional[str]:
    if phone is None:
        return None
    phone = phone.strip()
    if not phone:
        return None
    if not PHONE_RE.match(phone):
        raise ApiError(
            "El teléfono no es válido.",
            422,
            {field: "Usa solo números, espacios, +, - o paréntesis."},
        )
    digits = re.sub(r"\D", "", phone)
    if not 7 <= len(digits) <= 15:
        raise ApiError(
            "El teléfono debe tener entre 7 y 15 dígitos.",
            422,
            {field: "Revisa la cantidad de dígitos."},
        )
    return phone


def validate_store_code(code: str, field: str = "code") -> str:
    code = (code or "").strip().upper()
    if not STORE_CODE_RE.match(code):
        raise ApiError(
            "El código de tienda debe tener de 2 a 10 letras o números.",
            422,
            {field: "Ejemplo: CEN, NOR, BOG1."},
        )
    return code


def validate_role(role: str) -> str:
    role = (role or "").strip().lower()
    if role not in ROLES:
        raise ApiError(
            "El rol no es válido.",
            422,
            {"role": "Valores permitidos: superadministrador, administrador, vendedor."},
        )
    return role


def parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def parse_optional_int(value: Any, field: str, minimum: Optional[int] = None, maximum: Optional[int] = None) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(f"{field} debe ser un número entero.", 422, {field: "Valor no válido."}) from exc
    if minimum is not None and number < minimum:
        raise ApiError(f"{field} debe ser mayor o igual a {minimum}.", 422, {field: f"Mínimo {minimum}."})
    if maximum is not None and number > maximum:
        raise ApiError(f"{field} debe ser menor o igual a {maximum}.", 422, {field: f"Máximo {maximum}."})
    return number


def validate_cedula(document: str, field: str = "document_number") -> str:
    document = re.sub(r"[\s.\-]", "", str(document or ""))
    if not document.isdigit() or not (6 <= len(document) <= 12):
        raise ApiError(
            "La cédula debe contener entre 6 y 12 dígitos.",
            422,
            {field: "Cédula no válida."},
        )
    return document


def luhn_is_valid(number: str) -> bool:
    """Valida el dígito verificador de IMEI (algoritmo de Luhn)."""
    if not number or not number.isdigit():
        return False
    total = 0
    for index, char in enumerate(reversed(number)):
        digit = int(char)
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def validate_imei(imei: str, field: str = "imei") -> str:
    imei = re.sub(r"\s", "", str(imei or ""))
    if len(imei) != 15 or not imei.isdigit():
        raise ApiError(
            "El IMEI debe tener exactamente 15 dígitos.",
            422,
            {field: "IMEI de 15 dígitos."},
        )
    if not luhn_is_valid(imei):
        raise ApiError(
            "El IMEI no pasa la validación de Luhn. Verifica el número.",
            422,
            {field: "IMEI inválido."},
        )
    return imei


def to_decimal(value: Any, field: str, minimum: float = 0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(f"{field} debe ser un valor numérico.", 422, {field: "Valor no válido."}) from exc
    if number < minimum:
        raise ApiError(f"{field} no puede ser negativo.", 422, {field: "Valor no válido."})
    return round(number, 2)


def to_money(value: Any, field: str, minimum: float = 0) -> Decimal:
    """Convierte dinero a Decimal exacto con dos decimales."""
    if value is None or value == "":
        number = Decimal("0")
    else:
        try:
            number = Decimal(str(value).strip().replace(",", "."))
        except (InvalidOperation, ValueError) as exc:
            raise ApiError(f"{field} debe ser un valor numérico.", 422, {field: "Valor no válido."}) from exc
    number = number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if number < Decimal(str(minimum)):
        raise ApiError(
            f"{field} debe ser mayor o igual a {minimum}.",
            422,
            {field: f"Mínimo {minimum}."},
        )
    return number


def require_int(
    data: dict,
    field: str,
    label: str,
    minimum: Optional[int] = None,
    maximum: Optional[int] = None,
) -> int:
    value = data.get(field)
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(f"{label} es obligatorio y debe ser numérico.", 422, {field: "Valor no válido."}) from exc
    if minimum is not None and number < minimum:
        raise ApiError(f"{label} debe ser mayor o igual a {minimum}.", 422, {field: f"Mínimo {minimum}."})
    if maximum is not None and number > maximum:
        raise ApiError(f"{label} debe ser menor o igual a {maximum}.", 422, {field: f"Máximo {maximum}."})
    return number


def validate_sku(value: str, field: str = "sku") -> str:
    sku = str(value or "").strip().upper()
    if not SKU_RE.match(sku):
        raise ApiError(
            "El SKU debe tener de 2 a 60 caracteres: letras, números, punto, guion o guion bajo.",
            422,
            {field: "SKU no válido."},
        )
    return sku


def validate_barcode(value: str, field: str = "barcode") -> str:
    barcode = str(value or "").strip()
    if not BARCODE_RE.match(barcode):
        raise ApiError(
            "El código de barras debe tener de 4 a 60 caracteres, sin espacios.",
            422,
            {field: "Código de barras no válido."},
        )
    return barcode


def validate_document_type(value: str, field: str = "document_type") -> str:
    document_type = str(value or "CC").strip().upper()
    if document_type not in DOCUMENT_TYPES:
        raise ApiError(
            "El tipo de documento no es válido.",
            422,
            {field: "Valores permitidos: CC, CE, NIT, PAS."},
        )
    return document_type


def validate_choice(value: str, allowed: tuple[str, ...], label: str, field: str) -> str:
    normalized = str(value or "").strip().lower()
    if normalized not in allowed:
        raise ApiError(
            f"{label} no es válido.",
            422,
            {field: "Valores permitidos: " + ", ".join(allowed) + "."},
        )
    return normalized


def parse_device_warnings(value: Any, field: str = "warnings") -> list[str]:
    """Acepta una lista (o texto separado por comas) de avisos del teléfono.

    Devuelve los avisos sin repetir y en el orden fijo de DEVICE_WARNINGS.
    """
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = [part for part in value.split(",")]
    if not isinstance(value, (list, tuple)):
        raise ApiError("Los avisos no son válidos.", 422, {field: "Envía una lista de avisos."})
    chosen = set()
    for item in value:
        normalized = str(item or "").strip().lower().replace(" ", "_").replace("-", "_")
        if not normalized:
            continue
        if normalized not in DEVICE_WARNINGS:
            raise ApiError(
                "Uno de los avisos no es válido.",
                422,
                {field: "Valores permitidos: " + ", ".join(DEVICE_WARNINGS) + "."},
            )
        chosen.add(normalized)
    return [warning for warning in DEVICE_WARNINGS if warning in chosen]


def validate_attributes(value: Any, field: str = "attributes") -> dict:
    """Acepta un objeto JSON o un texto JSON y devuelve un objeto."""
    if value in (None, ""):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ApiError(
                "Los atributos deben ser un JSON válido.",
                422,
                {field: "JSON no válido."},
            ) from exc
    if not isinstance(value, dict):
        raise ApiError(
            "Los atributos deben ser un objeto JSON.",
            422,
            {field: "Se esperaba un objeto."},
        )
    if len(json.dumps(value, ensure_ascii=False)) > 8000:
        raise ApiError(
            "Los atributos son demasiado extensos.",
            422,
            {field: "Máximo 8000 caracteres."},
        )
    return value
