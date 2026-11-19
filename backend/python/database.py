"""
Motor y sesiones de SQLAlchemy para PostgreSQL.

- No se usa Flask-SQLAlchemy: el stack pedido es SQLAlchemy puro.
- La sesión se crea por request y se cierra con teardown_appcontext.
- El engine se crea de forma perezosa para que el arranque pueda validar
  primero la configuración y mostrar errores claros en español.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Generator, Optional

from flask import g
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from config import Config

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker] = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        if not Config.DATABASE_URL:
            raise RuntimeError("DATABASE_URL no está definida en .env.")
        _engine = create_engine(
            Config.DATABASE_URL,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_recycle=1800,
            future=True,
        )
    return _engine


def get_session_factory() -> sessionmaker:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
            future=True,
        )
    return _session_factory


def get_db() -> Session:
    """Sesión atada al contexto de la aplicación Flask."""
    if "db" not in g:
        g.db = get_session_factory()()
    return g.db


def close_db(exception: Optional[BaseException] = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        if exception is not None:
            db.rollback()
        db.close()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Context manager útil para scripts/tareas fuera de un request."""
    db = get_session_factory()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
