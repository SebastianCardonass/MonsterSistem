"""Aplica una migracion SQL statement por statement.

Uso: apply_migration.py <archivo.sql>
Strip de lineas de comentario: un '--' dentro de un string o un DROP ...
 CASCADE comentado romperia el split por ';', asi que se eliminan las
lineas de comentario completas antes de separar.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "python")))

from sqlalchemy import create_engine, text

from config import Config


def main() -> None:
    path = sys.argv[1]
    with open(path, "r", encoding="utf-8") as handle:
        lines = [
            line for line in handle.readlines()
            if not line.lstrip().startswith("--")
        ]
    script = "".join(lines)
    statements = [
        statement.strip() for statement in script.split(";")
        if statement.strip()
    ]
    engine = create_engine(Config.DATABASE_URL)
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
            print("OK:", statement.splitlines()[0][:90])
    print("MIGRATION_APPLIED")


if __name__ == "__main__":
    main()
