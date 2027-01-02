"""Regression tests for Param dataclass and _reject_json_constant in policy.catalog."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "policy" / "catalog.py"
_SPEC = importlib.util.spec_from_file_location("citadel_policy_catalog_test_param", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

Param = _MOD.Param
_reject_json_constant = _MOD._reject_json_constant


class TestPolicyCatalogParamDataclass(unittest.TestCase):
    def test_param_is_frozen_dataclass(self) -> None:
        param = Param(name="repo", kind="flag", flag="--repo", required=True, max_length=128)
        self.assertEqual(param.name, "repo")
        self.assertEqual(param.kind, "flag")
        self.assertEqual(param.flag, "--repo")
        self.assertTrue(param.required)
        self.assertEqual(param.max_length, 128)
        self.assertEqual(
            param, Param(name="repo", kind="flag", flag="--repo", required=True, max_length=128)
        )
        with self.assertRaises(AttributeError):
            param.name = "other"  # type: ignore[misc]

    def test_reject_json_constant_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            _reject_json_constant("NaN")


if __name__ == "__main__":
    unittest.main()
