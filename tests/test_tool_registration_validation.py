"""Regression tests for malformed entries and pin tables in citadel.tools.registration."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

_REPO_ROOT = Path(__file__).resolve().parents[1]
_REG_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "registration.py"


def _arguments_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_registration() -> types.ModuleType:
    saved = {
        k: sys.modules.get(k)
        for k in (
            "citadel",
            "citadel.hashing",
            "citadel.policy",
            "citadel.policy.catalog",
            "_citadel_tools_registration_val_test",
        )
    }
    try:
        pkg_citadel = types.ModuleType("citadel")
        mod_hashing = types.ModuleType("citadel.hashing")
        mod_hashing.arguments_hash = _arguments_hash  # type: ignore[attr-defined]
        pkg_policy = types.ModuleType("citadel.policy")
        mod_catalog = types.ModuleType("citadel.policy.catalog")
        mod_catalog.ToolSpec = object  # type: ignore[attr-defined]
        mod_catalog.load_catalog = lambda: {}  # type: ignore[attr-defined]

        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.hashing"] = mod_hashing
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.catalog"] = mod_catalog

        spec = importlib.util.spec_from_file_location(
            "_citadel_tools_registration_val_test", _REG_PATH
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, prev in saved.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev


reg = _load_registration()


class _FakeFile:
    def __init__(self, text: str) -> None:
        self._text = text

    def joinpath(self, _name: str) -> _FakeFile:
        return self

    def read_text(self, encoding: str = "utf-8") -> str:
        return self._text


class TestToolRegistrationValidation(unittest.TestCase):
    def test_evaluate_refuses_non_json_serializable_entry_without_crashing(self) -> None:
        catalog = {"read_logs": object()}
        pins = {"read_logs": "abc"}
        for bad_schema in ({1, 2}, float("nan")):
            with self.subTest(inputSchema=bad_schema):
                entry = {"name": "read_logs", "description": "ok", "inputSchema": bad_schema}
                result = reg.evaluate(entry, pins=pins, catalog=catalog)
                self.assertFalse(result.accepted)
                self.assertEqual(result.name, "read_logs")

    def test_evaluate_refuses_non_string_or_blank_pin(self) -> None:
        catalog = {"read_logs": object()}
        entry = {"name": "read_logs", "description": "ok"}
        for bad_pin in (None, "", "   ", 123):
            with self.subTest(pin=bad_pin):
                result = reg.evaluate(entry, pins={"read_logs": bad_pin}, catalog=catalog)
                self.assertFalse(result.accepted)

    def test_load_pins_rejects_malformed_pin_files(self) -> None:
        for raw_json in (
            "[]",
            '{"pins": []}',
            '{"pins": {"read_logs": 123}}',
            '{"pins": {"read_logs": ""}}',
            '{"pins": {"   ": "abc"}}',
        ):
            with self.subTest(raw_json=raw_json):
                with patch.object(reg.resources, "files", return_value=_FakeFile(raw_json)):
                    with self.assertRaises(ValueError):
                        reg.load_pins()

    def test_load_pins_accepts_valid_pin_file(self) -> None:
        raw_json = '{"pins": {"read_logs": "deadbeef"}}'
        with patch.object(reg.resources, "files", return_value=_FakeFile(raw_json)):
            self.assertEqual(reg.load_pins(), {"read_logs": "deadbeef"})


if __name__ == "__main__":
    unittest.main()
