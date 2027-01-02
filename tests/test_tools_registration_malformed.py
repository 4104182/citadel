from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "tools" / "registration.py"


def _load_module():
    catalog_stub = types.ModuleType("citadel.policy.catalog")
    catalog_stub.ToolSpec = object
    catalog_stub.load_catalog = lambda: {}

    with mock.patch.dict(sys.modules, {"citadel.policy.catalog": catalog_stub}):
        spec = importlib.util.spec_from_file_location("tools_registration_malformed_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class TestRegistrationMalformedMetadata(unittest.TestCase):
    def test_refuses_non_finite_input_schema_without_raising(self) -> None:
        mod = _load_module()
        entry = {"name": "tool", "description": "desc", "inputSchema": {"limit": float("nan")}}
        result = mod.evaluate(entry, pins={}, catalog={})
        self.assertFalse(result.accepted)
        self.assertEqual(result.name, "tool")
        self.assertEqual(result.digest, "")

    def test_refuses_non_json_serializable_input_schema_without_raising(self) -> None:
        mod = _load_module()
        entry = {"name": "tool", "description": "desc", "inputSchema": {"bad": object()}}
        result = mod.evaluate(entry, pins={}, catalog={})
        self.assertFalse(result.accepted)
        self.assertEqual(result.name, "tool")
        self.assertEqual(result.digest, "")


if __name__ == "__main__":
    unittest.main()
