"""Regression tests rejecting trailing newlines in skills agent names."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "skills.py"

_SPEC = importlib.util.spec_from_file_location("citadel_skills_under_test", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
skills = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = skills
_SPEC.loader.exec_module(skills)


class TestSkillsAgentNameNewline(unittest.TestCase):
    def test_pack_names_ignores_trailing_newline_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "docs\n").mkdir()
            self.assertEqual(skills.pack_names(root), frozenset({"docs"}))

    def test_load_pack_rejects_trailing_newline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(skills.SkillPackMissing):
                skills.load_pack("docs\n", directory=Path(tmp))


if __name__ == "__main__":
    unittest.main()
