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
    def test_baselines_and_data(self):
        for target, module, table, key in (
            ("admin", "certificates", "checks", "env"),
            ("public", "public_certificates", "public_checks", "name"),
        ):
            with self.subTest(target=target), closing(sqlite3.connect(":memory:")) as db:
                folder = ROOT / "db/migration" / target
                ddl = (folder / f"V001__create_{table}.sql").read_text(encoding="utf-8")
                init = (folder / "V002__initialize_missing_state.sql").read_text(encoding="utf-8")
                seed = (ROOT / "db/dev-seed" / target / "V001__sample_states.sql").read_text(encoding="utf-8")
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
