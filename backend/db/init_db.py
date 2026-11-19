#!/usr/bin/env python3
"""
MONSTER - Inicialización de PostgreSQL.

Uso (desde la raíz del proyecto):
    python backend/db/init_db.py              # crea BD si falta + schema + seed
    python backend/db/init_db.py --no-seed    # solo schema (borra y recrea tablas)
    python backend/db/init_db.py --production # solo schema, sin datos demo (servidor)
    python backend/db/init_db.py --seed-only  # solo datos de prueba
    python backend/db/init_db.py --skip-create

ADVERTENCIA: schema.sql elimina y vuelve a crear todas las tablas.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_DIR = Path(__file__).resolve().parent
SCHEMA_FILE = DB_DIR / "schema.sql"
SEED_FILE = DB_DIR / "seed.sql"


def configure_console() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def fail(message: str, hint: str | None = None, code: int = 1) -> None:
    print(f"\n[ERROR] {message}", file=sys.stderr)
    if hint:
        print(f"[AYUDA] {hint}", file=sys.stderr)
    raise SystemExit(code)


def load_database_url():
    load_dotenv(PROJECT_ROOT / ".env")
    raw = os.getenv("DATABASE_URL", "").strip()
    if not raw:
        fail(
            "DATABASE_URL no está definida.",
            "Copia .env.example a .env y configura la conexión a PostgreSQL.",
        )
    if not raw.startswith("postgresql"):
        fail(
            "DATABASE_URL debe ser una URL de PostgreSQL.",
            "Ejemplo: postgresql+psycopg2://monster_user:clave@localhost:5432/monster_db. "
            "SQLite no está soportado.",
        )
    url = make_url(raw)
    if not url.database:
        fail("DATABASE_URL no incluye el nombre de la base de datos.")
    if not url.username:
        fail("DATABASE_URL no incluye el usuario.")
    return url


def connection_params(url, database: str) -> dict:
    return {
        "host": url.host or "localhost",
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password or "",
        "dbname": database,
        "connect_timeout": 8,
        "client_encoding": "utf8",
        "application_name": "monster_init_db",
    }


def create_database_if_missing(url) -> bool:
    """Devuelve True si creó la base. Requiere permiso CREATEDB o superusuario."""
    dbname = url.database
    try:
        conn = psycopg2.connect(**connection_params(url, "postgres"))
    except psycopg2.OperationalError as exc:
        fail(
            f"No se pudo conectar a PostgreSQL: {exc}",
            "Verifica que el servicio esté encendido, el host/puerto y el usuario/clave. "
            "En Windows: Services > postgresql-x64-16. En Docker: docker ps.",
        )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
            if cur.fetchone():
                print(f"[OK] La base '{dbname}' ya existe.")
                return False
            cur.execute(
                sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8'").format(
                    sql.Identifier(dbname),
                    sql.Identifier(url.username),
                )
            )
            print(f"[OK] Base '{dbname}' creada.")
            return True
    except psycopg2.errors.InsufficientPrivilege as exc:
        fail(
            f"El usuario '{url.username}' no tiene permiso para crear la base: {exc}",
            "Pide a un superusuario que ejecute: ALTER ROLE <usuario> CREATEDB; "
            "o crea la base manualmente con psql (ver README_DB.md).",
        )
    except psycopg2.Error as exc:
        fail(f"No se pudo crear la base: {exc}", "Revisa README_DB.md.")
    finally:
        conn.close()


def run_sql_file(conn, path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    print(f"[..] Ejecutando {path.name} ...")
    try:
        with conn.cursor() as cur:
            cur.execute(text)
        print(f"[OK] {path.name} ejecutado correctamente.")
    except psycopg2.Error as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        fail(
            f"Error en {path.name}: {exc.pgerror or exc}",
            "Revisa el detalle anterior. Si el error es de sintaxis, corrige el archivo .sql.",
        )


def print_summary(conn) -> None:
    tables = [
        "stores", "users", "categories", "catalog_products", "devices",
        "people", "purchases", "sales", "maintenance_orders", "loans",
        "cash_closings",
    ]
    print("\n================ RESUMEN DE DATOS ================")
    with conn.cursor() as cur:
        cur.execute("SELECT version()")
        print(cur.fetchone()[0])
        print("-" * 52)
        for table in tables:
            cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
            print(f"{table:22s} {cur.fetchone()[0]:>8}")
    print("--------------------------------------------------\n")


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser(description="Crea/actualiza la base PostgreSQL de MONSTER.")
    parser.add_argument("--no-seed", action="store_true", help="Ejecuta solo schema.sql (sin datos).")
    parser.add_argument("--seed-only", action="store_true", help="Ejecuta solo seed.sql (requiere schema).")
    parser.add_argument("--skip-create", action="store_true", help="No intenta crear la base de datos.")
    parser.add_argument(
        "--production",
        action="store_true",
        help="Crea solo el esquema, sin datos de prueba (uso en producción).",
    )
    args = parser.parse_args()

    if args.production:
        args.no_seed = True

    if args.no_seed and args.seed_only:
        fail("Usa solo una opción: --no-seed o --seed-only.")
    if args.production and args.seed_only:
        fail("--production no acepta --seed-only.")

    url = load_database_url()
    print("MONSTER - Inicialización de base de datos PostgreSQL")
    print(f"Host: {url.host or 'localhost'} | Puerto: {url.port or 5432} | BD: {url.database} | Usuario: {url.username}")

    if not args.seed_only and not args.skip_create:
        create_database_if_missing(url)

    try:
        conn = psycopg2.connect(**connection_params(url, url.database))
    except psycopg2.OperationalError as exc:
        fail(
            f"No se pudo conectar a la base '{url.database}': {exc}",
            "Si la base no existe, ejecuta sin --skip-create o créala manualmente (README_DB.md).",
        )

    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)

    try:
        if not args.seed_only:
            print("\n[ADVERTENCIA] schema.sql elimina y recrea todas las tablas.")
            run_sql_file(conn, SCHEMA_FILE)
        if not args.no_seed:
            print("\n[ADVERTENCIA] seed.sql crea usuarios y datos de prueba. No usar en producción.")
            run_sql_file(conn, SEED_FILE)
        print_summary(conn)
    finally:
        conn.close()

    if args.production:
        print("[LISTO] Esquema de producción creado (sin datos de prueba).")
        print("       Crea el administrador con: python backend/db/create_admin.py")
    else:
        print("[LISTO] Ahora ejecuta: python backend/python/app.py")
        print("       Abre http://127.0.0.1:5000/login")


if __name__ == "__main__":
    main()
