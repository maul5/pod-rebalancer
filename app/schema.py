"""Validate existing SQLite state using the versioned DDL in memory only."""
from contextlib import closing
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
TABLES = {"admin": "checks", "public": "public_checks"}


def check_schema(db, target):
    table = TABLES[target]
    path = ROOT / "db" / "backend" / target / "ddl" / f"V001__create_{table}.sql"
    if path.resolve(strict=True) != path:
        raise ValueError("Unexpected DDL path")
    ddl = path.read_text(encoding="utf-8")
    if not db.execute("PRAGMA database_list").fetchone()[2]:
        db.execute(ddl)
        return
    query = f"PRAGMA main.table_info({table})"
    with closing(sqlite3.connect(":memory:")) as reference:
        reference.execute(ddl)
        expected = reference.execute(query).fetchall()
    if not expected or db.execute(query).fetchall() != expected:
        raise RuntimeError(f"Missing or incompatible {target} schema; migration required")
