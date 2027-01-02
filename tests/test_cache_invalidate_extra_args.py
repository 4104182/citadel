from __future__ import annotations

import importlib.util
import io
import sys
import types
import unittest
from contextlib import redirect_stderr
from pathlib import Path

if "psycopg" not in sys.modules:
    psycopg = types.ModuleType("psycopg")
    psycopg.connect = lambda *a, **kw: None
    psycopg.__path__ = []
    psycopg_types = types.ModuleType("psycopg.types")
    psycopg_types.__path__ = []
    psycopg_json = types.ModuleType("psycopg.types.json")
    psycopg_json.Jsonb = lambda obj: obj
    sys.modules["psycopg"] = psycopg
    sys.modules["psycopg.types"] = psycopg_types
    sys.modules["psycopg.types.json"] = psycopg_json

SCRIPT = Path(__file__).parents[1] / "scripts" / "cache-invalidate.py"
_SPEC = importlib.util.spec_from_file_location("cache_invalidate_cli_extra", SCRIPT)
assert _SPEC and _SPEC.loader
cli = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cli)


class _SpyStore:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def delete_tenant(self, tenant_id: str) -> int:
        self.calls.append(tenant_id)
        return 1


class TestCacheInvalidateExtraArgs(unittest.TestCase):
    def test_rejects_extra_positional_arguments_without_deleting(self) -> None:
        store = _SpyStore()
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = cli.main(["cache-invalidate.py", "lab-a", "lab-b"], backend=store)
        self.assertEqual(code, 2)
        self.assertEqual(store.calls, [])
        self.assertIn("usage: cache-invalidate.py TENANT", stderr.getvalue())

    def test_accepts_single_tenant_argument(self) -> None:
        store = _SpyStore()
        code = cli.main(["cache-invalidate.py", "lab-a"], backend=store)
        self.assertEqual(code, 0)
        self.assertEqual(store.calls, ["lab-a"])

    def test_rejects_blank_or_missing_tenant(self) -> None:
        store = _SpyStore()
        for argv in (["cache-invalidate.py"], ["cache-invalidate.py", "   "]):
            with self.subTest(argv=argv):
                code = cli.main(argv, backend=store)
                self.assertEqual(code, 2)
        self.assertEqual(store.calls, [])


if __name__ == "__main__":
    unittest.main()
