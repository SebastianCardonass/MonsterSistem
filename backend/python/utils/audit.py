"""Auditoría de operaciones sensibles."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from models import AuditLog, User
from utils.auth import client_ip


def log_audit(
    db: Session,
    *,
    user: Optional[User],
    action: str,
    entity_type: str,
    entity_id: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
    store_id: Optional[int] = None,
) -> None:
    entry = AuditLog(
        user_id=user.id if user else None,
        store_id=store_id if store_id is not None else (user.store_id if user else None),
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
        ip_address=client_ip(),
    )
    db.add(entry)
