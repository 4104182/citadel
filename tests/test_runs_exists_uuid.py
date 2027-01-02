"""Regression tests for UUID canonicalization in citadel.runs.PostgresRunStore.exists."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock


def _ensure_stub(name: str, attrs: dict[str, object] | None = None) -> None:
    if name in sys.modules:
        return
    try:
        if importlib.util.find_spec(name) is not None:
            return
    except (ImportError, ValueError):
        pass
    mod = types.ModuleType(name)
    for key, val in (attrs or {}).items():
        setattr(mod, key, val)
    sys.modules[name] = mod


def _load_runs():
    _ensure_stub("psycopg", {"Connection": object, "connect": lambda *a, **kw: None})
    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "runs.py"
    spec = importlib.util.spec_from_file_location("citadel_runs_uuid_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeConn:
    def __init__(self) -> None:
        self.params: list[tuple] = []

    def execute(self, _sql: str, params: tuple):
        self.params.append(params)
        return types.SimpleNamespace(fetchone=lambda: (1,))


class TestRunsExistsUuid(unittest.TestCase):
    def test_malformed_run_id_returns_false_without_query(self) -> None:
        mod = _load_runs()
        store = mod.PostgresRunStore("postgres://test")
        with mock.patch.object(mod, "tenant_connection") as mock_tc:
            for bad in ("not-a-uuid", "", None, 123):
                with self.subTest(bad=bad):
                    self.assertFalse(store.exists(tenant_id="lab-a", run_id=bad))
            mock_tc.assert_not_called()

    def test_canonicalizes_valid_uuid_before_sql(self) -> None:
        mod = _load_runs()
        canonical = "abcdef01-2345-6789-abcd-ef0123456789"
        for raw in (canonical.upper(), f"{{{canonical}}}", f"urn:uuid:{canonical}"):
            with self.subTest(raw=raw):
                conn = _FakeConn()

                @contextmanager
                def _fake_tc(_dsn, _tenant):
                    yield conn

                store = mod.PostgresRunStore("postgres://test")
                with mock.patch.object(mod, "tenant_connection", _fake_tc):
                    self.assertTrue(store.exists(tenant_id="lab-a", run_id=raw))
                self.assertEqual(conn.params, [(canonical,)])


if __name__ == "__main__":
    unittest.main()
