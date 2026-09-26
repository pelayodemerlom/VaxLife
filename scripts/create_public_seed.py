"""Create a public VaxLife seed database without any user-created data."""

import shutil
import sqlite3
import sys
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DATABASE = APP_ROOT / "vaxlife.db"
TARGET_DATABASE = APP_ROOT / "vaxlife_seed.db"
USER_TABLES = ("reminders", "vaccination_records", "profiles", "accounts")


def count_rows(connection, table):
    return connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]


def main():
    if not SOURCE_DATABASE.is_file():
        raise SystemExit(f"Source database not found: {SOURCE_DATABASE}")

    if TARGET_DATABASE.exists():
        raise SystemExit(f"Refusing to overwrite existing seed: {TARGET_DATABASE}")

    shutil.copy2(SOURCE_DATABASE, TARGET_DATABASE)

    connection = sqlite3.connect(TARGET_DATABASE)
    try:
        with connection:
            for table in USER_TABLES:
                connection.execute(f'DELETE FROM "{table}"')

            placeholders = ", ".join("?" for _ in USER_TABLES)
            connection.execute(
                f"DELETE FROM sqlite_sequence WHERE name IN ({placeholders})",
                USER_TABLES,
            )

        remaining = {
            table: count_rows(connection, table)
            for table in USER_TABLES
        }
        if any(remaining.values()):
            raise RuntimeError(f"User data remains in public seed: {remaining}")

        connection.execute("VACUUM")
    except Exception:
        connection.close()
        TARGET_DATABASE.unlink(missing_ok=True)
        raise
    else:
        connection.close()

    print(f"Created sanitized public seed: {TARGET_DATABASE}")
    print("Personal tables verified empty:", ", ".join(USER_TABLES))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Seed creation failed: {error}", file=sys.stderr)
        raise
