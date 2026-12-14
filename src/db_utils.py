import os
import sqlite3
from typing import Optional, Iterable, Set

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "logs.db")

DEFAULT_OWNED_BASE_DOMAINS: Set[str] = {
    "die-dingsens.de",
    "dietmar-knoll.de",
    "example.net",
    "example.org",
    "game.stresserbse.de",
    "herr-parkinson-comics.de",
    "highantdev.de",
    "koka-reborn.de",
    "mirco-schmitt.de",
    "sarkasmus-pur.de",
    "security-geraffel.de",
    "soc-panic.de",
    "soc-panik.de",
    "stresserbse.de",
    "yads-security.com",
    "yads-security.de",
}

# Webspace directories that do not follow the /public_html/<domain>/ default.
DEFAULT_DOMAIN_PATHS = {
    "koka-reborn.de": "public_html/koka-reborn",
    "game.stresserbse.de": "public_html/stresserbse-game",
}

# Domain suffix of internal-only admin/tool hosts (hwmon, doku, llmproxy, ...)
# that must not appear in any evaluation. Empty by default (nothing excluded);
# set INTERNAL_DOMAIN_SUFFIX=.internal.example.com in the environment. The bare
# domain (internal.example.com) is excluded as well.
INTERNAL_DOMAIN_SUFFIX = os.getenv("INTERNAL_DOMAIN_SUFFIX", "").strip().lower()

def normalize_domain(domain: str) -> str:
    """Strip port, lowercase, and trim trailing dots/whitespace."""
    if not domain:
        return ""
    d = domain.strip().lower()
    if ":" in d:
        d = d.split(":", 1)[0]
    return d.rstrip(".")

def is_internal_domain(domain: str, suffix: Optional[str] = None) -> bool:
    """True if domain is the internal suffix domain itself or below it."""
    suffix = (INTERNAL_DOMAIN_SUFFIX if suffix is None else suffix).strip().lower().lstrip(".")
    if not suffix or not domain:
        return False
    d = normalize_domain(domain)
    return d == suffix or d.endswith("." + suffix)

def get_owned_base_domains(conn: Optional[sqlite3.Connection] = None) -> Set[str]:
    """
    Returns the set of all owned base domains, combining database-configured domains
    and the built-in default base domains.
    """
    should_close = False
    if conn is None:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=5.0)
            should_close = True
        except Exception:
            return set(DEFAULT_OWNED_BASE_DOMAINS)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT domain FROM domain_configs")
        rows = cursor.fetchall()
        db_domains = set()
        for r in rows:
            val = r[0] if isinstance(r, (tuple, list)) else r["domain"]
            if val:
                normalized = normalize_domain(val)
                if normalized:
                    db_domains.add(normalized)
        if db_domains:
            return db_domains.union(DEFAULT_OWNED_BASE_DOMAINS)
        return set(DEFAULT_OWNED_BASE_DOMAINS)
    except Exception:
        return set(DEFAULT_OWNED_BASE_DOMAINS)
    finally:
        if should_close and conn:
            try:
                conn.close()
            except Exception:
                pass

def is_owned_domain(domain: str, base_domains: Optional[Iterable[str]] = None) -> bool:
    """
    Checks whether a given host/domain matches an owned base domain or any of its subdomains
    (e.g., 'sub.domain.com' or 'registry.yads-security.com' matches 'yads-security.com').
    """
    if not domain:
        return False
    d = normalize_domain(domain)
    if not d:
        return False
    bases = set(base_domains) if base_domains is not None else get_owned_base_domains()
    for base in bases:
        b = normalize_domain(base)
        if not b:
            continue
        if d == b or d.endswith("." + b):
            return True
    return False

def get_db():
    # Ensure data directory exists
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH, timeout=30.0) # Longer timeout for busy DB
    conn.row_factory = sqlite3.Row
    
    # Performance Tuning
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-2000") # ~2MB cache
    
    cursor = conn.cursor()
    # Ensure all tables exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ignored_errors (
            domain TEXT,
            path TEXT,
            status INTEGER,
            PRIMARY KEY (domain, path, status)
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS domain_configs (
            domain TEXT PRIMARY KEY,
            path TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ignored_ips (
            ip TEXT PRIMARY KEY
        )
    ''')
    
    # Tables for Integrity Monitoring
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS file_integrity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT,
            path TEXT,
            checksum TEXT,
            mtime REAL,
            last_checked TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(domain, path)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS integrity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT,
            path TEXT,
            change_type TEXT, -- 'added', 'modified', 'deleted'
            old_checksum TEXT,
            new_checksum TEXT,
            old_mtime REAL,
            new_mtime REAL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS llm_cache (
            prompt_hash TEXT PRIMARY KEY,
            response     TEXT NOT NULL,
            analyzed_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS security_false_positives (
            domain TEXT,
            path TEXT,
            PRIMARY KEY (domain, path)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_stats (
            day TEXT, -- YYYY-MM-DD
            domain TEXT,
            requests INTEGER,
            visitors INTEGER,
            bandwidth INTEGER,
            PRIMARY KEY (day, domain)
        )
    ''')
    cursor.execute("PRAGMA table_info(daily_stats)")
    if 'downloads' not in [col[1] for col in cursor.fetchall()]:
        cursor.execute("ALTER TABLE daily_stats ADD COLUMN downloads INTEGER DEFAULT 0")

    # Performance Indexes for large log tables
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON logs(timestamp)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_path ON logs(path)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_domain ON logs(domain)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_ip ON logs(ip)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_status ON logs(status)")
    # Initialize default settings
    defaults = {
        'base_path': '/public_html',
        'remote_log_path': '/public_html/logs',
        'conn_type': 'ftp' # Default to FTP
    }
    for k, v in defaults.items():
        cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    # Seed default base domains into domain_configs. Existing rows (and their
    # custom paths) stay untouched, so newly added defaults appear on upgrade.
    for d in sorted(DEFAULT_OWNED_BASE_DOMAINS):
        cursor.execute("INSERT OR IGNORE INTO domain_configs (domain, path) VALUES (?, ?)", (d, DEFAULT_DOMAIN_PATHS.get(d, f"/public_html/{d}/")))

    conn.commit()
    return conn
