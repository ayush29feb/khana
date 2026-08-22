"""One-shot import of an existing Khana SQLite database into Supabase Postgres.

Usage (from the cli/ directory):

    uv run python scripts/migrate_sqlite_to_supabase.py ../data/food.db

Reads DATABASE_URL the same way the CLI does (environment first, then
server/.env). Row IDs are preserved so photo files under data/images/, which
are named after those IDs, keep pointing at the right records.

The target tables must already exist (apply supabase/migrations/*.sql first)
and must be empty, unless --force is given.
"""

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg  # noqa: E402

from food_tracker.db import DATABASE_URL, ENV_FILE, libpq_url  # noqa: E402

# Import order matters: pantry_transactions references both of the others.
TABLES = [
    ("food_catalog", [
        "id", "name", "brand", "serving_size_g", "protein_per_serving",
        "carbs_per_serving", "fat_per_serving", "calories_per_serving",
        "health_notes", "label_photo_path", "category",
    ]),
    ("meals", [
        "id", "logged_at", "name", "protein_g", "carbs_g", "fat_g",
        "calories", "is_estimate", "notes", "photo_path",
    ]),
    ("goals", [
        "id", "name", "start_date", "end_date",
        "protein_g", "carbs_g", "fat_g", "calories",
    ]),
    ("pantry_transactions", [
        "id", "catalog_id", "delta", "reason", "meal_id", "occurred_at",
    ]),
]


def coerce(table: str, column: str, value):
    """Fix up the handful of values SQLite stores with a different type."""
    if value is None:
        # brand is NOT NULL DEFAULT '' in Postgres; SQLite allowed NULL.
        return "" if (table, column) == ("food_catalog", "brand") else None
    if (table, column) == ("meals", "is_estimate"):
        return bool(value)
    return value


def read_sqlite(db_path: Path) -> dict[str, list[tuple]]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows: dict[str, list[tuple]] = {}
    try:
        for table, columns in TABLES:
            cur = conn.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY id")
            rows[table] = [
                tuple(coerce(table, col, row[col]) for col in columns)
                for row in cur.fetchall()
            ]
    finally:
        conn.close()
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite_db", type=Path, help="path to data/food.db")
    parser.add_argument(
        "--force", action="store_true",
        help="import even if the Postgres tables already hold rows",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="report what would be imported, then roll back",
    )
    args = parser.parse_args()

    if not args.sqlite_db.is_file():
        print(f"✗ No such SQLite database: {args.sqlite_db}", file=sys.stderr)
        return 1
    if not DATABASE_URL:
        print(f"✗ DATABASE_URL is not set (looked in the environment and {ENV_FILE}).",
              file=sys.stderr)
        return 1

    rows = read_sqlite(args.sqlite_db)
    for table, _ in TABLES:
        print(f"  {table}: {len(rows[table])} rows")

    # psycopg wants the plain libpq URL, not SQLAlchemy's driver-qualified one.
    with psycopg.connect(libpq_url(DATABASE_URL)) as conn:
        with conn.cursor() as cur:
            if not args.force:
                nonempty = [
                    table for table, _ in TABLES
                    if cur.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                ]
                if nonempty:
                    print(
                        "✗ Target tables already contain data: "
                        + ", ".join(nonempty)
                        + "\n  Re-run with --force only if you mean to add to them.",
                        file=sys.stderr,
                    )
                    return 1

            for table, columns in TABLES:
                if not rows[table]:
                    continue
                placeholders = ", ".join(["%s"] * len(columns))
                cur.executemany(
                    f"INSERT INTO {table} ({', '.join(columns)}) "
                    f"VALUES ({placeholders})",
                    rows[table],
                )

            # IDs were inserted explicitly, so the sequences are still at 1.
            for table, _ in TABLES:
                cur.execute(
                    "SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                    "COALESCE((SELECT MAX(id) FROM " + table + "), 1), "
                    "(SELECT MAX(id) FROM " + table + ") IS NOT NULL)",
                    (table,),
                )

        if args.dry_run:
            conn.rollback()
            print("Dry run — rolled back.")
        else:
            conn.commit()
            print("✓ Import complete.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
