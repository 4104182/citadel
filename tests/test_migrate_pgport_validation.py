import importlib.util
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


MOD_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "migrate.py"


def _load_migrate():
    calls = []

    class _FakePsycopgError(Exception):
        pass

    psycopg_stub = types.ModuleType("psycopg")
    psycopg_stub.Error = _FakePsycopgError
    psycopg_stub.Connection = object

    def _connect(**kwargs):
        calls.append(kwargs)
        return object()

    psycopg_stub.connect = _connect

    saved_pg = sys.modules.get("psycopg")
    saved_mod = sys.modules.get("_citadel_migrate_pgport_test")
    try:
        sys.modules["psycopg"] = psycopg_stub
        spec = importlib.util.spec_from_file_location("_citadel_migrate_pgport_test", MOD_PATH)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module, calls
    finally:
        if saved_pg is None:
            sys.modules.pop("psycopg", None)
        else:
            sys.modules["psycopg"] = saved_pg
        if saved_mod is None:
            sys.modules.pop("_citadel_migrate_pgport_test", None)
        else:
            sys.modules["_citadel_migrate_pgport_test"] = saved_mod


class TestMigratePgPortValidation(unittest.TestCase):
    def test_invalid_or_out_of_range_pgport_raises_migration_error(self):
        mod, calls = _load_migrate()
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=True) as secret:
            secret.write("pw\n")
            secret.flush()
            for raw in ("", "   ", "abc", "0", "-1", "65536", "99999"):
                with self.subTest(raw=raw):
                    calls.clear()
                    env = {
                        "PGUSER": "citadel",
                        "PGDATABASE": "citadel",
                        "PGPASSWORD_FILE": secret.name,
                        "PGPORT": raw,
                    }
                    with patch.dict(os.environ, env, clear=False):
                        with self.assertRaises(mod.MigrationError):
                            mod._connect()
                    self.assertEqual(calls, [])

    def test_valid_and_default_pgport_connects(self):
        mod, calls = _load_migrate()
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=True) as secret:
            secret.write("pw\n")
            secret.flush()
            env = {
                "PGUSER": "citadel",
                "PGDATABASE": "citadel",
                "PGPASSWORD_FILE": secret.name,
                "PGPORT": " 5433 ",
            }
            with patch.dict(os.environ, env, clear=False):
                mod._connect()
            self.assertEqual(calls[-1]["port"], 5433)

            with patch.dict(os.environ, env, clear=False):
                os.environ.pop("PGPORT", None)
                mod._connect()
            self.assertEqual(calls[-1]["port"], 5432)


if __name__ == "__main__":
    unittest.main()
