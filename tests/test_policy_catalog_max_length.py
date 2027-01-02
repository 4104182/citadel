"""Regression tests for max_length validation in citadel.policy.catalog."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "policy" / "catalog.py"
_TOOLS_PATH = _REPO_ROOT / "src" / "citadel" / "policy" / "tools.json"

_SPEC = importlib.util.spec_from_file_location("citadel_policy_catalog_under_test", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
catalog = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = catalog
_SPEC.loader.exec_module(catalog)


def _fake_resources(text: str) -> mock.MagicMock:
    file_mock = mock.MagicMock()
    file_mock.read_text.return_value = text
    pkg_mock = mock.MagicMock()
    pkg_mock.joinpath.return_value = file_mock
    return pkg_mock


class TestPolicyCatalogMaxLength(unittest.TestCase):
    def _load_param(self, raw_param: dict) -> object:
        payload = {
            "tools": {
                "demo.tool": {
                    "tier": "T0",
                    "agent": "demo",
                    "params": [raw_param],
                }
            }
        }
        pkg = _fake_resources(json.dumps(payload))
        with mock.patch.object(catalog.resources, "files", return_value=pkg):
            return catalog.load_catalog()["demo.tool"].params[0]

    def test_real_catalog_loads(self) -> None:
        pkg = _fake_resources(_TOOLS_PATH.read_text(encoding="utf-8"))
        with mock.patch.object(catalog.resources, "files", return_value=pkg):
            loaded = catalog.load_catalog()
        self.assertGreater(len(loaded), 0)
        for spec in loaded.values():
            for param in spec.params:
                self.assertNotIsInstance(param.max_length, bool)
                self.assertGreaterEqual(param.max_length, 1)

    def test_rejects_invalid_max_length(self) -> None:
        for bad in (True, False, 0, -5, 12.5, "64"):
            with self.subTest(max_length=bad):
                with self.assertRaises(ValueError):
                    self._load_param({"name": "arg", "max_length": bad})

    def test_accepts_valid_max_length(self) -> None:
        param = self._load_param({"name": "arg", "max_length": 128})
        self.assertEqual(param.max_length, 128)
        default_param = self._load_param({"name": "arg"})
        self.assertEqual(default_param.max_length, 64)


if __name__ == "__main__":
    unittest.main()
