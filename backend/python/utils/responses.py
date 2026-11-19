"""Respuestas JSON uniformes: {ok, data} / {ok, message, errors}."""

from __future__ import annotations

from typing import Any, Optional

from flask import jsonify, make_response


def ok(data: Any = None, status: int = 200, extra: Optional[dict] = None):
    payload = {"ok": True, "data": data}
    if extra:
        payload.update(extra)
    return make_response(jsonify(payload), status)


def fail(message: str, status: int = 400, errors: Optional[dict] = None):
    payload = {"ok": False, "message": message}
    if errors:
        payload["errors"] = errors
    return make_response(jsonify(payload), status)
