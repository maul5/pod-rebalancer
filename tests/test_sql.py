import ast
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
                source = (ROOT / "app" / f"{module}.py").read_text(encoding="utf-8")
                runtime = next(node.value for node in ast.walk(ast.parse(source))
                               if isinstance(node, ast.Constant) and isinstance(node.value, str)
                               and node.value.startswith(f"CREATE TABLE IF NOT EXISTS {table} "))
                with closing(sqlite3.connect(":memory:")) as ref:
                    ref.execute(runtime)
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
