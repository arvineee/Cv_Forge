import argparse
import getpass
import json
import sqlite3
import sys
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    create_engine, MetaData, inspect, text,
    Integer, Boolean, DateTime, Date, JSON, Numeric
)
from sqlalchemy.engine import URL


SOURCE = "/home/cvforge/cvforge-emergency-backups/cvforge-final-before-postgres-20261213-075131.db"
APP_TABLES_EXCLUDE = {"alembic_version"}
BATCH_SIZE = 500


def convert(value, column, table_name, row_number):
    if value is None:
        return None

    typ = column.type

    try:
        if isinstance(typ, JSON):
            return json.loads(value) if isinstance(value, str) else value

        if isinstance(typ, Boolean):
            if value in (0, 1, True, False):
                return bool(value)
            raise ValueError(f"Unexpected boolean value: {value!r}")

        if isinstance(typ, DateTime):
            if isinstance(value, datetime):
                return value
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))

        if isinstance(typ, Date):
            if isinstance(value, date) and not isinstance(value, datetime):
                return value
            return date.fromisoformat(str(value))

        if isinstance(typ, Integer):
            return int(value)

        if isinstance(typ, Numeric):
            return Decimal(str(value))

        return value

    except Exception as exc:
        raise RuntimeError(
            f"Conversion failed: {table_name}, row {row_number}, "
            f"column {column.name}, value={str(value)[:100]!r}: {exc}"
        ) from exc


def dependency_order(tables):
    names = set(tables.keys())
    dependencies = {name: set() for name in names}

    for name, table in tables.items():
        for fk in table.foreign_keys:
            parent = fk.column.table.name
            if parent in names and parent != name:
                dependencies[name].add(parent)

    ordered = []
    while dependencies:
        ready = sorted(n for n, deps in dependencies.items() if not deps)
        if not ready:
            raise RuntimeError(
                "Foreign-key dependency cycle detected: "
                + ", ".join(sorted(dependencies))
            )

        for name in ready:
            ordered.append(name)
            dependencies.pop(name)
        for deps in dependencies.values():
            deps.difference_update(ready)

    return ordered


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute", action="store_true",
        help="Commit the transfer. Without this option, the transfer is rolled back."
    )
    args = parser.parse_args()

    print("Source SQLite backup:", SOURCE)

    source = sqlite3.connect(f"file:{SOURCE}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row

    integrity = source.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise RuntimeError(f"SQLite integrity check failed: {integrity}")
    print("SQLite integrity: OK")

    password = getpass.getpass("PostgreSQL password for cvforge: ")
    url = URL.create(
        "postgresql+psycopg2",
        username="cvforge",
        password=password,
        host="127.0.0.1",
        port=5432,
        database="cvforge",
    )

    engine = create_engine(url, pool_pre_ping=True)
    metadata = MetaData()
    metadata.reflect(bind=engine)

    sqlite_names = {
        row[0] for row in source.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        if row[0] not in APP_TABLES_EXCLUDE
    }

    pg_names = set(metadata.tables) - APP_TABLES_EXCLUDE

    if sqlite_names != pg_names:
        raise RuntimeError(
            f"Table mismatch. SQLite-only: {sorted(sqlite_names - pg_names)}; "
            f"PostgreSQL-only: {sorted(pg_names - sqlite_names)}"
        )

    tables = {name: metadata.tables[name] for name in sqlite_names}
    order = dependency_order(tables)

    # Ensure target is empty before either test or real transfer.
    with engine.connect() as conn:
        nonempty = []
        for name in sorted(tables):
            count = conn.execute(
                text(f'SELECT COUNT(*) FROM "{name}"')
            ).scalar_one()
            if count:
                nonempty.append(f"{name}={count}")

        if nonempty:
            raise RuntimeError(
                "PostgreSQL target is not empty. Nothing was changed: "
                + ", ".join(nonempty)
            )

    # Validate columns before inserting.
    for name in sorted(tables):
        sqlite_columns = {
            row[1] for row in source.execute(f'PRAGMA table_info("{name}")')
        }
        pg_columns = {col.name for col in tables[name].columns}
        if sqlite_columns != pg_columns:
            raise RuntimeError(
                f"Column mismatch in {name}: "
                f"SQLite-only={sqlite_columns - pg_columns}; "
                f"PostgreSQL-only={pg_columns - sqlite_columns}"
            )

    print("\nForeign-key insertion order:")
    print(" -> ".join(order))

    counts = {}
    transaction = None

    try:
        with engine.connect() as conn:
            transaction = conn.begin()

            for name in order:
                table = tables[name]
                rows = source.execute(f'SELECT * FROM "{name}"').fetchall()
                counts[name] = len(rows)
                print(f"\n{name}: {len(rows)} source records")

                columns = {col.name: col for col in table.columns}
                batch = []

                for row_number, row in enumerate(rows, start=1):
                    record = {}
                    for key in row.keys():
                        record[key] = convert(
                            row[key], columns[key], name, row_number
                        )
                    batch.append(record)

                    if len(batch) >= BATCH_SIZE:
                        conn.execute(table.insert(), batch)
                        batch.clear()

                if batch:
                    conn.execute(table.insert(), batch)

                actual = conn.execute(
                    table.count() if hasattr(table, "count")
                    else text(f'SELECT COUNT(*) FROM "{name}"')
                ).scalar_one()

                if actual != counts[name]:
                    raise RuntimeError(
                        f"Count mismatch in {name}: expected {counts[name]}, "
                        f"got {actual}"
                    )

            print("\n===== TRANSFER COUNT VERIFICATION =====")
            for name in sorted(counts):
                print(f"{name}: {counts[name]}")

            total = sum(counts.values())
            print(f"\nTotal application records: {total}")

            if args.execute:
                # Reset PostgreSQL sequences after explicit IDs are inserted.
                print("\nResetting PostgreSQL ID sequences...")
                for name, table in tables.items():
                    for column in table.columns:
                        if not column.primary_key:
                            continue
                        if not isinstance(column.type, Integer):
                            continue

                        sequence = conn.execute(
                            text(
                                "SELECT pg_get_serial_sequence(:table_name, :column_name)"
                            ),
                            {
                                "table_name": f"public.{name}",
                                "column_name": column.name,
                            },
                        ).scalar_one_or_none()

                        if sequence:
                            max_id = conn.execute(
                                text(
                                    f'SELECT MAX("{column.name}") FROM "{name}"'
                                )
                            ).scalar_one()
                            if max_id is not None:
                                conn.execute(
                                    text(
                                        "SELECT setval(CAST(:seq AS regclass), "
                                        ":max_id, true)"
                                    ),
                                    {"seq": sequence, "max_id": max_id},
                                )

                transaction.commit()
                print("\nSUCCESS: PostgreSQL transfer committed.")
            else:
                transaction.rollback()
                print("\nDRY RUN SUCCESS: All inserts tested and rolled back.")
                print("PostgreSQL remains empty.")

    except Exception:
        if transaction is not None and transaction.is_active:
            transaction.rollback()
        raise

    finally:
        source.close()
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nMIGRATION STOPPED: {error}", file=sys.stderr)
        sys.exit(1)
