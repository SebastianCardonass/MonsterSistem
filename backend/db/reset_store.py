#!/usr/bin/env python3
"""Reinicia una tienda desde el servidor: todo menos usuarios y configuración.

    python backend/db/reset_store.py --store "Tecnyphone Medellín"           # ensayo, no guarda
    python backend/db/reset_store.py --store "Tecnyphone Medellín" --apply   # borra de verdad

Haz primero un respaldo con pg_dump (ver deploy/README.md, sección 7).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BACKEND / "python"), str(BACKEND)]

from sqlalchemy import func, select, text  # noqa: E402

from app import create_app  # noqa: E402
from database import get_session_factory  # noqa: E402
from models import Store, User  # noqa: E402
from services import store_reset_service  # noqa: E402
from utils.errors import ApiError  # noqa: E402


def table_counts(db) -> dict[str, dict[str, int]]:
    """Filas por tienda de cada tabla con store_id, más las tablas globales."""
    result: dict[str, dict[str, int]] = {}
    tables = db.execute(text(
        "SELECT t.table_name, bool_or(c.column_name = 'store_id') FROM information_schema.tables t "
        "JOIN information_schema.columns c USING (table_schema, table_name) "
        "WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE' GROUP BY 1 ORDER BY 1"
    )).all()
    for table, has_store in tables:
        key = "coalesce(store_id::text, '-')" if has_store else "'total'"
        rows = db.execute(text(f'SELECT {key}, count(*) FROM "{table}" GROUP BY 1')).all()
        result[table] = {str(k): int(n) for k, n in rows}
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", required=True, help="Nombre exacto o código de la tienda")
    parser.add_argument("--apply", action="store_true", help="Guarda el borrado")
    args = parser.parse_args()

    create_app().test_request_context().push()
    db = get_session_factory()()
    try:
        stores = db.scalars(select(Store).where(
            Store.deleted_at.is_(None),
            (func.lower(Store.name) == args.store.lower()) | (Store.code == args.store.upper()),
        )).all()
        if len(stores) != 1:
            print(f"Se esperaba una tienda y hay {len(stores)}. No se borró nada.")
            return 1
        store = stores[0]
        actor = db.scalars(select(User).where(
            User.role == "superadministrador", User.deleted_at.is_(None), User.is_active
        ).order_by(User.id)).first()
        before = table_counts(db)
        result = store_reset_service.reset_store(
            db, actor, store, confirmations=store_reset_service.CONFIRMATIONS, everything=True
        )
        after = table_counts(db)
        changes = {
            table: {key: [before[table].get(key, 0), after[table].get(key, 0)]
                    for key in sorted(set(before[table]) | set(after[table]))
                    if before[table].get(key, 0) != after[table].get(key, 0)}
            for table in before
        }
        print(json.dumps({
            "tienda": [store.id, store.name],
            "resumen": result,
            "filas [antes, después] por tienda": {k: v for k, v in changes.items() if v},
        }, ensure_ascii=False, indent=2))
        others = {
            table: keys for table, keys in changes.items()
            if any(key not in (str(store.id), "total") for key in keys)
        }
        if others:
            print("Cambiarían filas de otra tienda. No se guardó nada:", others)
            return 1
        if args.apply:
            db.commit()
            print("LISTO: borrado guardado.")
        else:
            print("ENSAYO: no se guardó nada. Usa --apply para borrar.")
        return 0
    except ApiError as error:
        print("No se borró nada:", error.message)
        return 1
    finally:
        db.rollback()
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
