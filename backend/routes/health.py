"""Estado de la API y de la conexión PostgreSQL."""

from __future__ import annotations

from flask import Blueprint
from sqlalchemy import text

from database import get_db
from utils.auth import get_current_user
from utils.responses import fail, ok

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.get("/health")
def health():
    try:
        db = get_db()
        row = db.execute(text("SELECT version() AS version, NOW() AS server_time")).mappings().one()
        payload = {
            "status": "ok",
            "database": "connected",
            "server_time": row["server_time"].isoformat(),
        }
        actor = get_current_user()
        if actor is not None and actor.role == "superadministrador":
            payload["database_version"] = row["version"]
        return ok(payload)
    except Exception:
        return fail("El servicio de base de datos no está disponible.", 503)
