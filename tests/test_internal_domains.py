import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db_utils import is_internal_domain
from src import purge_internal

SUFFIX = ".internal.example.com"


class IsInternalDomainTest(unittest.TestCase):
    def test_subdomains_and_bare_domain_are_internal(self):
        for d in ("yads.internal.example.com", "a.b.internal.example.com", "internal.example.com", "YADS.Internal.Example.com:443", "yads.internal.example.com."):
            self.assertTrue(is_internal_domain(d, SUFFIX), d)

    def test_public_and_lookalike_domains_are_not(self):
        for d in ("example.com", "www.example.com", "notinternal.example.com", "internal.example.com.evil.net", "xinternal.example.com", ""):
            self.assertFalse(is_internal_domain(d, SUFFIX), d)

    def test_empty_suffix_excludes_nothing(self):
        self.assertFalse(is_internal_domain("yads.internal.example.com", ""))


class PurgeInternalTest(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        c = sqlite3.connect(self.db)
        c.execute("create table logs(id integer primary key, domain, path)")
        c.execute("create table daily_stats(day, domain, requests)")
        c.executemany("insert into logs(domain, path) values(?, ?)", [
            ("yads.internal.example.com", "/"), ("internal.example.com", "/"), ("example.com", "/"), ("stresserbse.de", "/x")])
        c.executemany("insert into daily_stats values(?, ?, ?)", [
            ("2026-10-01", "yads.internal.example.com", 5), ("2026-10-01", "example.com", 7)])
        c.commit()
        c.close()

    def rows(self, table):
        c = sqlite3.connect(self.db)
        try:
            return [r[0] for r in c.execute(f"select domain from {table} order by domain")]
        finally:
            c.close()

    def test_dry_run_deletes_nothing(self):
        self.assertEqual(purge_internal.main(False, self.db, SUFFIX), 0)
        self.assertEqual(len(self.rows("logs")), 4)

    def test_apply_deletes_only_internal_rows(self):
        self.assertEqual(purge_internal.main(True, self.db, SUFFIX), 0)
        self.assertEqual(self.rows("logs"), ["example.com", "stresserbse.de"])
        self.assertEqual(self.rows("daily_stats"), ["example.com"])

    def test_refuses_without_suffix(self):
        self.assertEqual(purge_internal.main(True, self.db, ""), 1)
        self.assertEqual(len(self.rows("logs")), 4)


if __name__ == "__main__":
    unittest.main()
