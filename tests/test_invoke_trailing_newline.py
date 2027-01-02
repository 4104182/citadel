from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "tools" / "invoke.py"


def _load_module():
    catalog_stub = types.ModuleType("citadel.policy.catalog")
    catalog_stub.ToolSpec = object
    catalog_stub.load_catalog = lambda: {}

    allowlist_stub = types.ModuleType("citadel.tools.allowlist")
    allowlist_stub.AllowedCommand = object
    allowlist_stub.CommandDenied = RuntimeError
    allowlist_stub.load_allowlist = lambda: ()
    allowlist_stub.match = lambda *a, **kw: None

    with mock.patch.dict(
        sys.modules,
        {"citadel.policy.catalog": catalog_stub, "citadel.tools.allowlist": allowlist_stub},
    ):
        spec = importlib.util.spec_from_file_location("invoke_newline_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class TestInvokeRejectTrailingNewline(unittest.TestCase):
    def test_value_pattern_rejects_trailing_newline(self) -> None:
        mod = _load_module()
        self.assertIsNone(mod._VALUE.match("api\n"))
        self.assertIsNotNone(mod._VALUE.match("api"))

    def test_resolve_does_not_rewrite_service_with_trailing_newline(self) -> None:
        mod = _load_module()
        self.assertEqual(mod._resolve({"service": "api\n"}), {"service": "api\n"})
        self.assertEqual(mod._resolve({"service": "api"}), {"service": "citadel-api-1"})

    def test_numeric_filter_pattern_rejects_trailing_newline(self) -> None:
        mod = _load_module()
        self.assertIsNone(mod._NUMERIC_FILTER.match(">1000\n"))
        self.assertIsNotNone(mod._NUMERIC_FILTER.match(">1000"))


if __name__ == "__main__":
    unittest.main()
