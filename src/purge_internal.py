#!/usr/bin/env python3
"""
One-off cleanup: remove everything that belongs to internal-only hosts
(INTERNAL_DOMAIN_SUFFIX, e.g. .internal.example.com) from the database, so the
dashboard lists and totals no longer contain them.

Dry run by default; pass --apply to delete. Make a copy of data/logs.db first.
Tables follow src/cleanup_domains.py. daily_stats rows of deleted days are
removed too, so historic totals shrink accordingly.

Usage (inside the container, working dir /app): python3 -m src.purge_internal [--apply]
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db_utils import DB_PATH, INTERNAL_DOMAIN_SUFFIX, is_internal_domain

TABLES = [
    "logs",
    "daily_stats",
    "processed_files",
    "domain_configs",
    "file_integrity",
    "integrity_logs",
    "ignored_errors",
    "security_false_positives",
]


def main(apply: bool, db_path: str = DB_PATH, suffix: str = INTERNAL_DOMAIN_SUFFIX) -> int:
    if not suffix.strip().lstrip("."):
        print("INTERNAL_DOMAIN_SUFFIX is not set; refusing to run.")
        return 1
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.create_function("is_internal", 1, lambda d: 1 if is_internal_domain(d, suffix) else 0)
    cursor = conn.cursor()
    existing = {r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

    total = 0
    for table in TABLES:
        if table not in existing:
            continue
        count = cursor.execute(f"SELECT COUNT(*) FROM {table} WHERE is_internal(domain)").fetchone()[0]
        if count:
            domains = cursor.execute(f"SELECT COUNT(DISTINCT domain) FROM {table} WHERE is_internal(domain)").fetchone()[0]
            print(f"{table}: {count} rows, {domains} domains")
            total += count
            if apply:
                cursor.execute(f"DELETE FROM {table} WHERE is_internal(domain)")
    if not total:
        print("Nothing to delete.")
        return 0
    if not apply:
        print("Dry run, nothing deleted. Use --apply to delete.")
        return 0
    conn.commit()
    print(f"Deleted {total} rows.")
    return 0


if __name__ == "__main__":
    sys.exit(main("--apply" in sys.argv[1:]))
