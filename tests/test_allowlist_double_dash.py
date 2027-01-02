from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_allowlist() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "tools" / "allowlist.py"
    spec = importlib.util.spec_from_file_location("_citadel_allowlist_dd_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["_citadel_allowlist_dd_test_mod"] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.pop("_citadel_allowlist_dd_test_mod", None)


class TestAllowlistDoubleDash(unittest.TestCase):
    def _entry(self, mod: types.ModuleType, *, max_positional: int = 1) -> object:
        return mod.AllowedCommand(
            id="cmd",
            agent="ops",
            tier="T0",
            argv=("cmd",),
            flags=frozenset({"-v"}),
            flags_with_value=frozenset(),
            max_positional=max_positional,
            content_risk="none",
        )

    def test_dash_prefixed_arg_after_double_dash_is_positional(self) -> None:
        mod = _load_allowlist()
        entry = self._entry(mod, max_positional=1)
        self.assertTrue(mod._matches(entry, ["cmd", "--", "-pattern"]))

    def test_allowed_flag_after_double_dash_counts_against_max_positional(self) -> None:
        mod = _load_allowlist()
        entry = self._entry(mod, max_positional=0)
        with self.assertRaises(mod.CommandDenied) as ctx:
            mod._matches(entry, ["cmd", "--", "-v"])
        self.assertIn("too many positional arguments", str(ctx.exception))

    def test_second_double_dash_counts_as_positional(self) -> None:
        mod = _load_allowlist()
        entry = self._entry(mod, max_positional=0)
        with self.assertRaises(mod.CommandDenied) as ctx:
            mod._matches(entry, ["cmd", "--", "--"])
        self.assertIn("too many positional arguments", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
