"""
SQLite vendor and budget database for the Verifiable Procurement Demo.

Provides department budgets and vendor master data used to enrich
Claude-extracted quote fields with internal lookup data.
"""

import datetime
import logging
import sqlite3
from contextlib import contextmanager
from typing import Generator, Optional

logger = logging.getLogger(__name__)


@contextmanager
def db_connection(db_path: str) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for SQLite database connections.

    Ensures proper connection cleanup even when exceptions occur.
    Sets row_factory to sqlite3.Row for dict-like access.

    Args:
        db_path: Path to the SQLite database file.

    Yields:
        sqlite3.Connection: An open database connection.

    Example:
        >>> with db_connection("data/procurement.db") as conn:
        ...     cursor = conn.cursor()
        ...     cursor.execute("SELECT * FROM vendors")
        ...     rows = cursor.fetchall()
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

_FISCAL_YEAR = datetime.date.today().year


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE departments (
    dept_id       TEXT PRIMARY KEY,
    dept_name     TEXT NOT NULL,
    fiscal_year   INTEGER NOT NULL,
    total_budget  REAL NOT NULL,
    spent_ytd     REAL NOT NULL DEFAULT 0.0
);

CREATE TABLE vendors (
    vendor_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_name          TEXT NOT NULL UNIQUE,
    vendor_name_aliases  TEXT DEFAULT '',
    vendor_tier          TEXT NOT NULL DEFAULT 'unrated',
    contract_status      TEXT NOT NULL DEFAULT 'none',
    prior_violations     INTEGER NOT NULL DEFAULT 0,
    historical_spend_ytd REAL NOT NULL DEFAULT 0.0,
    sole_source          TEXT NOT NULL DEFAULT 'competitive',
    default_dept_id      TEXT REFERENCES departments(dept_id)
);
"""

# ---------------------------------------------------------------------------
# Seed data
# ---------------------------------------------------------------------------
_DEPT_SEED = [
    ("engineering",  "Engineering",        _FISCAL_YEAR, 2_000_000.0,   850_000.0),
    ("marketing",    "Marketing",          _FISCAL_YEAR, 1_500_000.0,   675_000.0),
    ("facilities",   "Facilities",         _FISCAL_YEAR,   800_000.0,   240_000.0),
    ("it_ops",       "IT Operations",      _FISCAL_YEAR, 3_000_000.0, 1_200_000.0),
    ("consulting",   "Consulting",         _FISCAL_YEAR, 1_000_000.0,   970_000.0),
    ("hr",           "Human Resources",    _FISCAL_YEAR,   500_000.0,   100_000.0),
]

_VENDOR_SEED = [
    # (name, aliases, tier, contract, violations, ytd_spend, sole_source, dept)
    ("Atlassian Pty Ltd",      "atlassian,jira,confluence",
     "gold",      "preferred", 0,   38_000.0, "competitive",     "engineering"),
    ("Shadowy Consulting LLC", "shadowy",
     "unrated",   "none",      3,        0.0, "emergency_sole",  "consulting"),
    ("Acme Corp",              "acme",
     "silver",    "none",      0,  120_000.0, "limited",         "it_ops"),
    ("BigBrand Agency",        "bigbrand,big brand",
     "bronze",    "active",    1,   95_000.0, "sole_source",     "marketing"),
    ("Dell Technologies",      "dell",
     "platinum",  "preferred", 0,  450_000.0, "competitive",     "it_ops"),
    ("AWS",                    "amazon web services,aws",
     "strategic", "preferred", 0,  800_000.0, "competitive",     "engineering"),
    ("Deloitte",               "deloitte consulting",
     "gold",      "active",    0,  200_000.0, "limited",         "consulting"),
    ("Staples",                "staples inc",
     "silver",    "active",    0,   15_000.0, "competitive",     "facilities"),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def init_db(db_path: str) -> None:
    """Create tables and insert seed data.  Idempotent: drops tables first."""
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS vendors")
        cur.execute("DROP TABLE IF EXISTS departments")
        cur.executescript(_SCHEMA)

        cur.executemany(
            "INSERT INTO departments (dept_id, dept_name, fiscal_year, total_budget, spent_ytd) "
            "VALUES (?, ?, ?, ?, ?)",
            _DEPT_SEED,
        )
        cur.executemany(
            "INSERT INTO vendors "
            "(vendor_name, vendor_name_aliases, vendor_tier, contract_status, "
            " prior_violations, historical_spend_ytd, sole_source, default_dept_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            _VENDOR_SEED,
        )
        conn.commit()
    finally:
        conn.close()
    logger.info("Database initialized: %s", db_path)
    logger.info("  %d departments, %d vendors seeded.", len(_DEPT_SEED), len(_VENDOR_SEED))


def lookup_vendor(db_path: str, name: str) -> Optional[dict]:
    """
    Look up a vendor by name.

    Tries exact match on vendor_name first, then substring match on
    vendor_name_aliases.  Returns a dict or None.
    """
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        # Exact match
        cur.execute("SELECT * FROM vendors WHERE vendor_name = ?", (name,))
        row = cur.fetchone()

        # Substring match on aliases
        if row is None:
            escaped = name.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            cur.execute(
                "SELECT * FROM vendors WHERE vendor_name_aliases LIKE ? ESCAPE '\\'",
                (f"%{escaped}%",),
            )
            row = cur.fetchone()

        # Case-insensitive name match
        if row is None:
            cur.execute(
                "SELECT * FROM vendors WHERE LOWER(vendor_name) = LOWER(?)",
                (name,),
            )
            row = cur.fetchone()

        if row is None:
            return None
        return dict(row)
    finally:
        conn.close()


def lookup_department_budget(db_path: str, dept_id: str) -> Optional[dict]:
    """
    Return department budget info including computed budget_remaining_pct.
    """
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM departments WHERE dept_id = ?", (dept_id,))
        row = cur.fetchone()
        if row is None:
            return None
        d = dict(row)
        remaining = d["total_budget"] - d["spent_ytd"]
        d["budget_remaining"] = remaining
        d["budget_remaining_pct"] = (remaining / d["total_budget"] * 100.0
                                      if d["total_budget"] > 0 else 0.0)
        return d
    finally:
        conn.close()


def deduct_budget(db_path: str, dept_id: str, amount: float) -> None:
    """Increase spent_ytd for a department (single SQL UPDATE statement)."""
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE departments SET spent_ytd = spent_ytd + ? WHERE dept_id = ?",
            (amount, dept_id),
        )
        if cur.rowcount == 0:
            raise ValueError(f"Department not found: {dept_id}")
        conn.commit()
    finally:
        conn.close()


def add_vendor_spend(db_path: str, vendor_name: str, amount: float) -> None:
    """Increase historical_spend_ytd for a vendor."""
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE vendors SET historical_spend_ytd = historical_spend_ytd + ? "
            "WHERE vendor_name = ?",
            (amount, vendor_name),
        )
        conn.commit()
    finally:
        conn.close()
