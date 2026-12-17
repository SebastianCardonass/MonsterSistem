"""Lectura de parámetros de consulta con errores en español."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from flask import request
from sqlalchemy import DateTime, cast, func

from utils.errors import ApiError
from utils.validations import parse_bool


def query_int(name: str) -> Optional[int]:
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ApiError(f"El parámetro {name} debe ser numérico.", 400) from exc


def query_text(name: str) -> Optional[str]:
    raw = request.args.get(name)
    if raw is None:
        return None
    value = raw.strip()
    return value or None


def query_flag(name: str, default: bool = False) -> bool:
    return parse_bool(request.args.get(name), default)


def business_date_filters(
    column, timezone_name: str, start: Optional[date] = None, end: Optional[date] = None,
):
    """Rango inclusivo de fechas locales, con límites sobre la columna indexada."""
    filters = []
    if start is not None:
        filters.append(column >= func.timezone(timezone_name, cast(start, DateTime())))
    if end is not None:
        next_midnight = cast(end, DateTime()) + timedelta(days=1)
        filters.append(column < func.timezone(timezone_name, next_midnight))
    return filters
