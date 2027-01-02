from __future__ import annotations

import importlib
import sys
import types
import unittest
from contextlib import nullcontext


def _install_psycopg_stub() -> None:
    if "psycopg" in sys.modules:
        return
    try:
        import psycopg  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    mod = types.ModuleType("psycopg")
    mod.Connection = object  # type: ignore[attr-defined]

    class _Conn:
        def __enter__(self) -> _Conn:
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def transaction(self) -> object:
            return nullcontext()

        def execute(self, *_a: object, **_kw: object) -> None:
            pass

    mod.connect = lambda _dsn: _Conn()  # type: ignore[attr-defined]
    sys.modules["psycopg"] = mod


_install_psycopg_stub()
db = importlib.import_module("citadel.db")


class TestTenantConnectionValidation(unittest.TestCase):
    def test_rejects_empty_whitespace_and_non_string_tenant(self) -> None:
        for bad in ("", "   ", "\t\n", None, 123):
            with self.assertRaises(ValueError):
                with db.tenant_connection("fake://dsn", bad):  # type: ignore[arg-type]
                    pass

    def test_accepts_non_blank_tenant(self) -> None:
        with db.tenant_connection("fake://dsn", "tenant-a") as conn:
            self.assertIsNotNone(conn)


if __name__ == "__main__":
    unittest.main()
