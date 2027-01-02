"""Regression tests for Key dataclass and _reject_json_constant in evals.baseline."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "evals" / "baseline.py"

# Stub sibling modules so baseline.py can be tested without optional dependencies.
_graders_stub = types.ModuleType("citadel.evals.graders")
_graders_stub.Grade = object
_schema_stub = types.ModuleType("citadel.evals.schema")
_schema_stub.Case = object
_schema_stub.DatasetError = type("DatasetError", (ValueError,), {})
_citadel_stub = types.ModuleType("citadel")
_evals_stub = types.ModuleType("citadel.evals")
sys.modules.setdefault("citadel", _citadel_stub)
sys.modules.setdefault("citadel.evals", _evals_stub)
sys.modules["citadel.evals.graders"] = _graders_stub
sys.modules["citadel.evals.schema"] = _schema_stub

_SPEC = importlib.util.spec_from_file_location("citadel_evals_baseline_test_key", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

Key = _MOD.Key
_reject_json_constant = _MOD._reject_json_constant


class TestBaselineKeyDataclass(unittest.TestCase):
    def test_key_is_frozen_dataclass_with_expected_fields(self) -> None:
        key = Key(dataset="v1", prompts="p1", model="m1")
        self.assertEqual(key.dataset, "v1")
        self.assertEqual(key.prompts, "p1")
        self.assertEqual(key.model, "m1")
        self.assertEqual(key.judge, _MOD.OFFLINE)
        self.assertEqual(key, Key(dataset="v1", prompts="p1", model="m1"))
        with self.assertRaises(AttributeError):
            key.model = "m2"  # type: ignore[misc]

    def test_reject_json_constant_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            _reject_json_constant("NaN")


if __name__ == "__main__":
    unittest.main()
