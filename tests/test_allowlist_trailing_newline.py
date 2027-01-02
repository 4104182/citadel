"""Regression tests rejecting trailing newlines in allowlist token checks."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "allowlist.py"

_SPEC = importlib.util.spec_from_file_location("citadel_tools_allowlist_nl_test", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
allowlist = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = allowlist
_SPEC.loader.exec_module(allowlist)


class TestAllowlistTrailingNewline(unittest.TestCase):
    def test_rejects_trailing_newline_in_operator_path(self) -> None:
        with self.assertRaises(allowlist.CommandDenied):
            allowlist._check_operator_path(["gh", "pr", "create", "--body-file", "/tmp/body.txt\n"], 3)

    def test_rejects_trailing_newline_in_star_filter(self) -> None:
        self.assertFalse(allowlist._is_star_filter(["gh", "search", "repos", "--stars", ">100\n"], 4))
        with self.assertRaises(allowlist.CommandDenied):
            allowlist._check_tokens(["gh", "search", "repos", "--stars", ">100\n"])

    def test_rejects_trailing_newline_in_compare_segment_and_ref(self) -> None:
        self.assertFalse(allowlist._is_repo_segment("owner\n"))
        self.assertFalse(allowlist._is_range("main...fix/1\n"))
        self.assertFalse(allowlist._is_range("main\n...fix/1"))

    def test_accepts_valid_values(self) -> None:
        self.assertEqual(
            allowlist._check_operator_path(["gh", "pr", "create", "--body-file", "/tmp/body.txt"], 3),
            2,
        )
        self.assertTrue(allowlist._is_star_filter(["gh", "search", "repos", "--stars", ">100"], 4))
        self.assertTrue(allowlist._is_repo_segment("owner"))
        self.assertTrue(allowlist._is_range("main...fix/1"))


if __name__ == "__main__":
    unittest.main()
