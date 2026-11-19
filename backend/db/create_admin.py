#!/usr/bin/env python3
"""Crea la tienda y el usuario administrador inicial (sin datos de prueba).

Uso (desde la raíz del proyecto):
    ADMIN_EMAIL=admin@tudominio.com ADMIN_PASSWORD='...' python backend/db/create_admin.py

Variables:
    ADMIN_EMAIL      Obligatoria.
    ADMIN_PASSWORD   Si falta y hay terminal, se solicita de forma interactiva.
    ADMIN_NAME       Nombre completo (por defecto "Administrador").
    ADMIN_PHONE      Opcional.
    ADMIN_ROLE       superadministrador (por defecto) o administrador.
    STORE_NAME       Obligatoria si el rol es administrador.
    STORE_CODE       Obligatoria si el rol es administrador (2 a 10 letras/números).
    STORE_ADDRESS    Opcional.
    STORE_PHONE      Opcional.
"""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend" / "python"))

from utils.auth import hash_password  # noqa: E402
from utils.errors import ApiError  # noqa: E402
from utils.validations import (  # noqa: E402
    validate_email,
    validate_password,
    validate_phone,
    validate_role,
    validate_store_code,
)


def fail(message: str, hint: str | None = None, code: int = 1) -> None:
    print(f"\n[ERROR] {message}", file=sys.stderr)
    if hint:
        print(f"[AYUDA] {hint}", file=sys.stderr)
    raise SystemExit(code)


def connect():
    load_dotenv(PROJECT_ROOT / ".env")
    raw = os.getenv("DATABASE_URL", "").strip()
    if not raw:
        fail("DATABASE_URL no está definida.", "Configura el archivo .env en la raíz del proyecto.")
    if not raw.startswith("postgresql"):
        fail("DATABASE_URL debe apuntar a PostgreSQL.")
    url = make_url(raw)
    try:
        return psycopg2.connect(
            host=url.host or "localhost",
            port=url.port or 5432,
            user=url.username,
            password=url.password or "",
            dbname=url.database,
            connect_timeout=8,
            client_encoding="utf8",
        )
    except psycopg2.OperationalError as exc:
        fail(f"No se pudo conectar a PostgreSQL: {exc}", "Revisa DATABASE_URL y que PostgreSQL esté activo.")


def read_password() -> str:
    raw = os.getenv("ADMIN_PASSWORD", "")
    if raw:
        return raw
    if not sys.stdin.isatty():
        fail(
            "Falta ADMIN_PASSWORD.",
            "Exporta la contraseña antes de ejecutar: ADMIN_PASSWORD='...' python backend/db/create_admin.py",
        )
    first = getpass.getpass("Contraseña del administrador: ")
    second = getpass.getpass("Repite la contraseña: ")
    if first != second:
        fail("Las contraseñas no coinciden.")
    return first


def env_text(name: str, label: str, minimum: int = 1) -> str | None:
    value = os.getenv(name, "").strip()
    if not value:
        return None
    if len(value) < minimum:
        fail(f"{label} debe tener al menos {minimum} caracteres.")
    return value


def main() -> None:
    try:
        email = validate_email(os.getenv("ADMIN_EMAIL", ""))
        password = validate_password(read_password())
        role = validate_role(os.getenv("ADMIN_ROLE", "superadministrador"))
        full_name = env_text("ADMIN_NAME", "El nombre", 3) or "Administrador"
        phone = validate_phone(env_text("ADMIN_PHONE", "El teléfono", 7))
    except ApiError as exc:
        fail(exc.message)

    conn = connect()
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM users WHERE lower(email) = lower(%s) AND deleted_at IS NULL",
                (email,),
            )
            if cur.fetchone():
                print(f"[OK] El usuario {email} ya existe. No se modificó nada.")
                conn.rollback()
                return

            store_id = None
            store_label = "sin tienda (superadministrador)"
            if role != "superadministrador":
                store_name = env_text("STORE_NAME", "El nombre de la tienda", 3)
                raw_code = os.getenv("STORE_CODE", "").strip()
                if not store_name or not raw_code:
                    fail(
                        "Faltan STORE_NAME o STORE_CODE.",
                        "Un administrador debe tener tienda. Define ambas variables.",
                    )
                try:
                    store_code = validate_store_code(raw_code)
                except ApiError as exc:
                    fail(exc.message)

                cur.execute(
                    "SELECT id, name FROM stores WHERE code = %s AND deleted_at IS NULL",
                    (store_code,),
                )
                row = cur.fetchone()
                if row:
                    store_id, store_label = row[0], row[1]
                else:
                    cur.execute(
                        """
                        INSERT INTO stores (name, code, address, phone, timezone, is_active)
                        VALUES (%s, %s, %s, %s, %s, TRUE)
                        RETURNING id
                        """,
                        (
                            store_name,
                            store_code,
                            os.getenv("STORE_ADDRESS", "").strip() or None,
                            os.getenv("STORE_PHONE", "").strip() or None,
                            os.getenv("STORE_TIMEZONE", "America/Bogota"),
                        ),
                    )
                    store_id = cur.fetchone()[0]
                    store_label = store_name

            cur.execute(
                """
                INSERT INTO users (store_id, full_name, email, password_hash, role, phone, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                RETURNING id
                """,
                (
                    store_id,
                    full_name,
                    email,
                    hash_password(password),
                    role,
                    phone,
                ),
            )
            user_id = cur.fetchone()[0]
        conn.commit()
    except psycopg2.errors.UndefinedTable:
        conn.rollback()
        fail(
            "No existe el esquema de la base de datos.",
            "Ejecuta primero: python backend/db/init_db.py --production",
        )
    except psycopg2.Error as exc:
        conn.rollback()
        fail(f"No se pudo crear el administrador: {exc.pgerror or exc}")
    finally:
        conn.close()

    print("\n[LISTO] Usuario administrador creado.")
    print(f"  ID:     {user_id}")
    print(f"  Correo: {email}")
    print(f"  Rol:    {role}")
    print(f"  Tienda: {store_label}")
    print("  Contraseña: la que definiste (no se muestra por seguridad).\n")


if __name__ == "__main__":
    main()
