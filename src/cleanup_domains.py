#!/usr/bin/env python3
"""
DomainStats cleanup utility:
Removes any records in SQLite (logs, daily_stats, processed_files, etc.)
and directories in data/raw that do not belong to the owned base domains
or their valid subdomains.
"""
import os
import sys
import shutil

# Ensure parent directory is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db_utils import get_db, is_owned_domain, get_owned_base_domains, DB_PATH

def cleanup_database(dry_run=False):
    if not os.path.exists(DB_PATH):
        print(f"Database {DB_PATH} does not exist. Nothing to clean.")
        return

    conn = get_db()
    cursor = conn.cursor()
    owned_bases = get_owned_base_domains(conn)
    print(f"Owned base domains ({len(owned_bases)}): {', '.join(sorted(owned_bases))}")

    tables_with_domain = [
        ("logs", "domain"),
        ("daily_stats", "domain"),
        ("processed_files", "domain"),
        ("domain_configs", "domain"),
        ("file_integrity", "domain"),
        ("integrity_logs", "domain"),
        ("ignored_errors", "domain"),
        ("security_false_positives", "domain"),
    ]

    total_purged = 0

    for table, col in tables_with_domain:
        try:
            cursor.execute(f"SELECT DISTINCT {col} FROM {table}")
            distinct_domains = [row[0] for row in cursor.fetchall() if row[0]]
            unowned = [d for d in distinct_domains if not is_owned_domain(d, owned_bases)]

            if not unowned:
                continue

            print(f"Table '{table}': found {len(unowned)} unowned domain(s): {unowned[:10]}{'...' if len(unowned) > 10 else ''}")

            for d in unowned:
                cursor.execute(f"SELECT COUNT(*) FROM {table} WHERE {col} = ?", (d,))
                count = cursor.fetchone()[0]
                if dry_run:
                    print(f"  [DRY RUN] Would delete {count} row(s) for domain '{d}' from {table}")
                else:
                    cursor.execute(f"DELETE FROM {table} WHERE {col} = ?", (d,))
                    print(f"  Deleted {count} row(s) for domain '{d}' from {table}")
                    total_purged += count
        except Exception as e:
            print(f"Warning checking table '{table}': {e}")

    if not dry_run:
        conn.commit()
        print(f"\nDatabase cleanup completed. Total rows deleted: {total_purged}")
        if total_purged > 0:
            print("Vacuuming database...")
            conn.execute("VACUUM")
    else:
        print("\nDry-run completed. No database changes were made.")

    conn.close()

def cleanup_raw_data(dry_run=False):
    raw_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
    if not os.path.isdir(raw_dir):
        return

    owned_bases = get_owned_base_domains()
    print(f"\nChecking raw data directory: {raw_dir}")

    for item in os.listdir(raw_dir):
        item_path = os.path.join(raw_dir, item)
        if os.path.isdir(item_path):
            if not is_owned_domain(item, owned_bases):
                if dry_run:
                    print(f"  [DRY RUN] Would remove unowned raw directory: {item}")
                else:
                    print(f"  Removing unowned raw directory: {item}")
                    shutil.rmtree(item_path, ignore_errors=True)

if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    if dry_run:
        print("=== RUNNING IN DRY RUN MODE ===")
    cleanup_database(dry_run=dry_run)
    cleanup_raw_data(dry_run=dry_run)
