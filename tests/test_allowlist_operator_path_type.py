from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_allowlist() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "tools" / "allowlist.py"
    spec = importlib.util.spec_from_file_location("_citadel_allowlist_op_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["_citadel_allowlist_op_test_mod"] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.pop("_citadel_allowlist_op_test_mod", None)


class TestAllowlistOperatorPathType(unittest.TestCase):
    def test_rejects_non_string_body_file_value_with_command_denied(self) -> None:
        mod = _load_allowlist()
        for bad_value in (None, 123, ["/tmp/a.txt"], {"p": "/tmp/a.txt"}):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(mod.CommandDenied):
                    mod._check_tokens(["gh", "pr", "create", "--body-file", bad_value])

    def test_accepts_valid_operator_txt_path(self) -> None:
        mod = _load_allowlist()
        mod._check_tokens(["gh", "pr", "create", "--body-file", "/tmp/pr_body.txt"])


if __name__ == "__main__":
    unittest.main()
