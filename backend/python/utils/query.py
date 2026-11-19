"""Lectura de parámetros de consulta con errores en español."""

from __future__ import annotations

from typing import Optional

from flask import request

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
