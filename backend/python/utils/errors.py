"""Errores de API con mensajes en español."""

from __future__ import annotations

from typing import Any, Dict, Optional


class ApiError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
        errors: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors or {}

    def to_dict(self) -> dict:
        payload: Dict[str, Any] = {"ok": False, "message": self.message}
        if self.errors:
            payload["errors"] = self.errors
        return payload
