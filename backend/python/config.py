"""
Configuración central de MONSTER.

Toda la configuración sensible vive en el archivo .env de la raíz del proyecto.
Este módulo carga el .env una sola vez y expone una clase Config simple.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DB_DIR = BACKEND_DIR / "db"

load_dotenv(PROJECT_ROOT / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"La variable {name} debe ser un número entero.") from exc


class Config:
    SECRET_KEY: str = os.getenv("SECRET_KEY", "")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    FLASK_ENV: str = os.getenv("FLASK_ENV", "development")
    LOAN_ALERT_DAYS: int = _env_int("LOAN_ALERT_DAYS", 5)
    STORE_TIMEZONE: str = os.getenv("STORE_TIMEZONE", "America/Bogota")
    TICKET_WIDTH_MM: int = _env_int("TICKET_WIDTH_MM", 80)
    WARRANTY_DAYS: int = _env_int("WARRANTY_DAYS", 365)
    SESSION_HOURS: int = _env_int("SESSION_HOURS", 12)

    JWT_ALGORITHM: str = "HS256"
    AUTH_COOKIE_NAME: str = "monster_token"
    CSRF_COOKIE_NAME: str = "monster_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    DEBUG: bool = FLASK_ENV == "development"
    COOKIE_SECURE: bool = FLASK_ENV == "production"
    PREFERRED_URL_SCHEME: str = "https" if FLASK_ENV == "production" else "http"

    JSON_SORT_KEYS: bool = False
    MAX_CONTENT_LENGTH: int = 8 * 1024 * 1024  # 8 MB (fotos/importaciones futuras)
    # Fotos de equipos en Cloudflare R2 (API compatible con S3).
    R2_ACCOUNT_ID: str = os.getenv("R2_ACCOUNT_ID", "").strip()
    R2_ACCESS_KEY_ID: str = os.getenv("R2_ACCESS_KEY_ID", "").strip()
    R2_SECRET_ACCESS_KEY: str = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()
    R2_BUCKET: str = os.getenv("R2_BUCKET", "").strip()
    # URL pública del bucket (dominio propio o https://pub-xxxx.r2.dev), sin "/" final.
    R2_PUBLIC_URL: str = os.getenv("R2_PUBLIC_URL", "").strip().rstrip("/")
    # Sin R2 configurado (desarrollo local) las fotos se guardan en esta carpeta.
    UPLOADS_DIR: Path = Path(os.getenv("UPLOADS_DIR") or (PROJECT_ROOT / "uploads"))
    # Bot de Telegram (BotFather). Sin token no se envían avisos ni se
    # aceptan comandos; el resto de la aplicación funciona igual.
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    # Opcional: si falta, se consulta una vez con getMe.
    TELEGRAM_BOT_USERNAME: str = os.getenv("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@")
    # Bot de WhatsApp (Meta for Developers), solo para consultas. Si falta
    # alguno de estos valores queda apagado y el resto funciona igual.
    WHATSAPP_NUMBER: str = "".join(filter(str.isdigit, os.getenv("WHATSAPP_NUMBER", "")))
    WHATSAPP_PHONE_NUMBER_ID: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    WHATSAPP_ACCESS_TOKEN: str = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    WHATSAPP_APP_SECRET: str = os.getenv("WHATSAPP_APP_SECRET", "").strip()
    WHATSAPP_VERIFY_TOKEN: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip()
    WHATSAPP_API_VERSION: str = os.getenv("WHATSAPP_API_VERSION", "").strip() or "v26.0"


def validate_config() -> None:
    """Falla rápido con un mensaje claro si falta configuración crítica."""
    missing: list[str] = []

    if Config.FLASK_ENV not in ("development", "production"):
        raise RuntimeError("FLASK_ENV solo admite 'development' o 'production'.")

    if not Config.DATABASE_URL:
        missing.append("DATABASE_URL")
    elif not Config.DATABASE_URL.startswith("postgresql"):
        raise RuntimeError(
            "DATABASE_URL debe apuntar a PostgreSQL "
            "(ej. postgresql+psycopg2://usuario:clave@localhost:5432/monster_db). "
            "Este proyecto NO soporta SQLite."
        )

    if not Config.SECRET_KEY or Config.SECRET_KEY.startswith("cambia_"):
        missing.append("SECRET_KEY (genera una clave larga y aleatoria)")
    elif Config.FLASK_ENV == "production" and len(Config.SECRET_KEY) < 32:
        raise RuntimeError(
            "En producción SECRET_KEY debe tener al menos 32 caracteres. "
            "Genera una con: python -c \"import secrets; print(secrets.token_urlsafe(64))\""
        )

    if Config.TICKET_WIDTH_MM not in (58, 80):
        raise RuntimeError("TICKET_WIDTH_MM solo admite 58 u 80.")

    if Config.LOAN_ALERT_DAYS < 1:
        raise RuntimeError("LOAN_ALERT_DAYS debe ser mayor o igual a 1.")

    if Config.WARRANTY_DAYS < 1:
        raise RuntimeError("WARRANTY_DAYS debe ser mayor o igual a 1.")

    if missing:
        raise RuntimeError(
            "Falta configuración en el archivo .env: " + ", ".join(missing) +
            ". Copia .env.example a .env y completa los valores."
        )
