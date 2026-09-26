"""Reset the ephemeral runtime database from the sanitized public seed."""

import os
import shutil
import sqlite3
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
SEED_DATABASE = APP_ROOT / "vaxlife_seed.db"
runtime_setting = os.environ.get("VAXLIFE_DATABASE_PATH", "vaxlife_runtime.db")
RUNTIME_DATABASE = Path(runtime_setting)
if not RUNTIME_DATABASE.is_absolute():
    RUNTIME_DATABASE = APP_ROOT / RUNTIME_DATABASE

USER_TABLES = ("accounts", "profiles", "vaccination_records", "reminders")


def main():
    if not SEED_DATABASE.is_file():
        raise SystemExit(f"Sanitized seed database not found: {SEED_DATABASE}")

    with sqlite3.connect(SEED_DATABASE) as connection:
        counts = {
            table: connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]
            for table in USER_TABLES
        }

    if any(counts.values()):
        raise SystemExit(f"Refusing unsafe seed with user data: {counts}")

    shutil.copy2(SEED_DATABASE, RUNTIME_DATABASE)
    print(f"Prepared ephemeral runtime database: {RUNTIME_DATABASE}")


if __name__ == "__main__":
    main()
