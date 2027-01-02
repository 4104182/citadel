from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "tools" / "allowlist.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("allowlist_newline_test", MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


class TestAllowlistRejectTrailingNewline(unittest.TestCase):
    def test_rejects_trailing_newline_in_numeric_star_filter(self) -> None:
        mod = _load_module()
        with self.assertRaises(mod.CommandDenied):
            mod._check_tokens(["gh", "search", "repos", "--stars", ">1000\n"])

    def test_rejects_trailing_newline_in_operator_path(self) -> None:
        mod = _load_module()
        with self.assertRaises(mod.CommandDenied):
            mod._check_tokens(["gh", "pr", "create", "--body-file", "/tmp/body.txt\n"])

    def test_allows_clean_star_filter_and_operator_path(self) -> None:
        mod = _load_module()
        mod._check_tokens(["gh", "search", "repos", "--stars", ">1000"])
        mod._check_tokens(["gh", "pr", "create", "--body-file", "/tmp/body.txt"])


if __name__ == "__main__":
    unittest.main()
