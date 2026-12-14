#!/usr/bin/env python3
"""
One-off migration: apply the path rules of src/domain_split.py to rows that
are already in the logs table (for example the stresserbse.de rows that belong
to game.stresserbse.de).

Dry run by default. Pass --apply to write; make a copy of data/logs.db first.
daily_stats follows by itself: the next aggregation run recomputes every day
that is still present in logs.

Usage (inside the container, working dir /app): python3 -m src.resplit_domains [--apply]
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db_utils import DB_PATH
from src.domain_split import SPLIT_RULES, split_domain


def main(apply: bool) -> int:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    moved = {}
    updates = []
    for domain in SPLIT_RULES:
        for row_id, path in cursor.execute("SELECT id, path FROM logs WHERE domain = ?", (domain,)).fetchall():
            new_domain, new_path = split_domain(domain, path)
            if new_domain != domain:
                updates.append((new_domain, new_path, row_id))
                key = (domain, new_domain)
                moved[key] = moved.get(key, 0) + 1

    for (src, dst), count in sorted(moved.items()):
        print(f"{src} -> {dst}: {count} rows")
    if not updates:
        print("Nothing to move.")
        return 0
    if not apply:
        print("Dry run, nothing written. Use --apply to write.")
        return 0

    cursor.executemany("UPDATE logs SET domain = ?, path = ? WHERE id = ?", updates)
    conn.commit()
    print(f"Updated {len(updates)} rows.")
    return 0


if __name__ == "__main__":
    sys.exit(main("--apply" in sys.argv[1:]))
