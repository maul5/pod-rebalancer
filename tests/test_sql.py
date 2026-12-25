import tempfile
from app.schema import check_schema
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def schema(db, table):
    return db.execute(f"PRAGMA table_info({table})").fetchall()


class SqlHistory(unittest.TestCase):
    def test_sql_layout(self):
        versions = set()
        for path in (ROOT / "db").rglob("*.sql"):
            rel = path.relative_to(ROOT / "db").as_posix()
            self.assertEqual(path.resolve(), path)
            self.assertRegex(rel, r"^(backend/(admin|public)/(ddl|dml)|test/seed/(admin|public))/V[0-9]{3}__[a-z0-9_]+\.sql$")
            group, target, kind, name = rel.split("/")
            scope = target if group == "backend" else kind
            key = (group, scope, name.split("__")[0])
            self.assertNotIn(key, versions)
            versions.add(key)
        self.assertFalse(list((ROOT / "app").rglob("*.sql")))

    def test_baselines_and_data(self):
        for target, module, table, key in (
            ("admin", "certificates", "checks", "env"),
            ("public", "public_certificates", "public_checks", "name"),
        ):
            with self.subTest(target=target), closing(sqlite3.connect(":memory:")) as db:
                folder = ROOT / "db/backend" / target
                ddl = (folder / "ddl" / f"V001__create_{table}.sql").read_text(encoding="utf-8")
                init = (folder / "dml/V002__initialize_missing_state.sql").read_text(encoding="utf-8")
                seed = (ROOT / "db/test/seed" / target / "V001__sample_states.sql").read_text(encoding="utf-8")
                db.execute(ddl)
                with closing(sqlite3.connect(":memory:")) as ref:
                    check_schema(ref, target)
                    self.assertTrue(schema(db, table))
                    self.assertEqual(schema(db, table), schema(ref, table))
                self.assertEqual(db.execute(seed).rowcount, 2)
                db.commit()
                before = db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                self.assertEqual([json.loads(s)["failed"] for _, s in before], [False, True])
                db.execute(ddl)
                self.assertEqual(db.execute(seed).rowcount, 0)
                for value in (None, " ", before[1][0]):
                    self.assertEqual(db.execute(init, {key: value}).rowcount, 0)
                self.assertEqual(db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall(), before)
                for count in (1, 0):
                    self.assertEqual(db.execute(init, {key: "new.invalid"}).rowcount, count)
                db.rollback()
                self.assertEqual(db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall(), before)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_persistent_schema_is_never_created_or_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.db"
            with closing(sqlite3.connect(path)) as db:
                with self.assertRaises(RuntimeError):
                    check_schema(db, "admin")
                self.assertEqual(schema(db, "checks"), [])
                db.execute((ROOT / "db/backend/admin/ddl/V001__create_checks.sql").read_text())
                db.execute("INSERT INTO checks VALUES ('example', '{}')")
                db.commit()
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                check_schema(db, "admin")
                self.assertEqual(db.execute("SELECT * FROM checks").fetchall(), [("example", "{}")])
                with self.assertRaises(RuntimeError):
                    check_schema(db, "public")
