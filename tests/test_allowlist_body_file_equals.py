from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_allowlist() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "tools" / "allowlist.py"
    spec = importlib.util.spec_from_file_location("_citadel_allowlist_eq_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["_citadel_allowlist_eq_test_mod"] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.pop("_citadel_allowlist_eq_test_mod", None)


class TestAllowlistBodyFileEqualsForm(unittest.TestCase):
    def test_rejects_equals_form_with_disallowed_paths(self) -> None:
        mod = _load_allowlist()
        for bad in (
            "--body-file=/etc/passwd",
            "--body-file=/proc/self/environ",
            "--body-file=/tmp/../etc/passwd",
            "--body-file=relative.txt",
            "--body-file=",
        ):
            with self.subTest(bad=bad), self.assertRaises(mod.CommandDenied):
                mod._check_tokens(["gh", "issue", "create", bad])

    def test_accepts_equals_form_with_valid_operator_txt_path(self) -> None:
        mod = _load_allowlist()
        mod._check_tokens(["gh", "issue", "create", "--body-file=/tmp/issue_body.txt"])


if __name__ == "__main__":
    unittest.main()
