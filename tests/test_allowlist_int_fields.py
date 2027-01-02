"""Regression tests for integer field validation in load_allowlist."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "allowlist.py"
_COMMANDS_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "commands.json"

_SPEC = importlib.util.spec_from_file_location("citadel_tools_allowlist_under_test", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
allowlist = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = allowlist
_SPEC.loader.exec_module(allowlist)


def _fake_resources(text: str) -> mock.MagicMock:
    file_mock = mock.MagicMock()
    file_mock.read_text.return_value = text
    pkg_mock = mock.MagicMock()
    pkg_mock.joinpath.return_value = file_mock
    return pkg_mock


def _base_entry(**overrides: object) -> dict:
    entry: dict = {
        "id": "demo.cmd",
        "agent": "demo",
        "tier": "T0",
        "argv": ["demo", "cmd"],
        "flags": [],
        "flags_with_value": [],
    }
    entry.update(overrides)
    return entry


class TestAllowlistIntFields(unittest.TestCase):
    def _load_with(self, entry: dict) -> tuple:
        pkg = _fake_resources(json.dumps({"version": 1, "commands": [entry]}))
        with mock.patch.object(allowlist.resources, "files", return_value=pkg):
            return allowlist.load_allowlist()

    def test_real_allowlist_loads(self) -> None:
        pkg = _fake_resources(_COMMANDS_PATH.read_text(encoding="utf-8"))
        with mock.patch.object(allowlist.resources, "files", return_value=pkg):
            commands = allowlist.load_allowlist()
        self.assertGreater(len(commands), 0)
        for cmd in commands:
            self.assertNotIsInstance(cmd.max_positional, bool)
            self.assertGreaterEqual(cmd.max_positional, 0)
            if cmd.output_limit is not None:
                self.assertNotIsInstance(cmd.output_limit, bool)
                self.assertGreaterEqual(cmd.output_limit, 1)

    def test_rejects_invalid_max_positional(self) -> None:
        for bad in (True, False, -1, 1.5, "1"):
            with self.subTest(max_positional=bad):
                with self.assertRaises(ValueError):
                    self._load_with(_base_entry(max_positional=bad))

    def test_rejects_invalid_output_limit(self) -> None:
        for bad in (True, False, 0, -100, 12.5, "64"):
            with self.subTest(output_limit=bad):
                with self.assertRaises(ValueError):
                    self._load_with(_base_entry(output_limit=bad))

    def test_accepts_valid_values(self) -> None:
        commands = self._load_with(_base_entry(max_positional=0, output_limit=1024))
        self.assertEqual(commands[0].max_positional, 0)
        self.assertEqual(commands[0].output_limit, 1024)


if __name__ == "__main__":
    unittest.main()
