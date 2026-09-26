import json
import sqlite3
import sys
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
USER_TABLES = ("accounts", "profiles", "vaccination_records", "reminders")


def main():
    if len(sys.argv) > 2:
        raise SystemExit("Usage: audit_demo_readiness.py [database]")

    database_path = Path(
        sys.argv[1] if len(sys.argv) == 2 else "vaxlife_seed.db"
    )
    if not database_path.is_absolute():
        database_path = APP_ROOT / database_path

    if not database_path.is_file():
        raise SystemExit(f"Database not found: {database_path}")

    connection = sqlite3.connect(database_path)
    try:
        tables = [
            row[0]
            for row in connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
                ORDER BY name
                """
            )
        ]
        counts = {
            table: connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]
            for table in tables
        }
        schemas = {
            table: connection.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()[0]
            for table in USER_TABLES
        }
        print(
            json.dumps(
                {
                    "database": str(database_path),
                    "tables": tables,
                    "counts": counts,
                    "schemas": schemas,
                },
                indent=2,
            )
        )
    finally:
        connection.close()


if __name__ == "__main__":
    main()
