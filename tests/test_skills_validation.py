from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "skills.py"

spec = importlib.util.spec_from_file_location("citadel.skills", MODULE_PATH)
assert spec and spec.loader
skills = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = skills
spec.loader.exec_module(skills)


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class SkillsValidationTests(unittest.TestCase):
    def test_load_pack_rejects_non_string_agent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for bad in (None, 123, b"ops"):
                with self.subTest(bad=bad):
                    with self.assertRaises(skills.SkillPackMissing):
                        skills.load_pack(bad, Path(tmp))  # type: ignore[arg-type]

    def test_check_manifest_rejects_non_string_or_empty_file_values(self) -> None:
        path = Path("skills/ops/manifest.json")
        for files in (
            {"SKILL.md": None},
            {"SKILL.md": 123},
            {"SKILL.md": ""},
            {"SKILL.md": "sha256:ok", "ref.md": None},
        ):
            raw = {
                "agent": "ops",
                "pack": "ops-1.0.0",
                "version": "1.0.0",
                "files": files,
            }
            with self.subTest(files=files):
                with self.assertRaises(skills.SkillPackError):
                    skills._check_manifest(raw, path, "ops")

    def test_pinned_path_rejects_non_string_and_backslash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for bad in (None, 42, "sub\\..\\escape.md"):
                with self.subTest(bad=bad):
                    with self.assertRaises(skills.SkillPackError):
                        skills._pinned_path(folder, bad)  # type: ignore[arg-type]

    def test_verified_wraps_invalid_utf8_as_skill_pack_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = b"\xff\xfe\xfd"
            (folder / "SKILL.md").write_bytes(data)
            with self.assertRaises(skills.SkillPackError):
                skills._verified(folder, "SKILL.md", _sha256(data))

    def test_write_manifests_rejects_non_object_existing_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "ops"
            pack.mkdir()
            (pack / "SKILL.md").write_text("# Ops\n", encoding="utf-8")
            (pack / "manifest.json").write_text("[]\n", encoding="utf-8")
            with self.assertRaises(skills.SkillPackError):
                skills.write_manifests(root)

    def test_valid_pack_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "ops"
            pack.mkdir()
            body = b"# Ops\n"
            (pack / "SKILL.md").write_bytes(body)
            manifest = {
                "agent": "ops",
                "pack": "ops-1.0.0",
                "version": "1.0.0",
                "files": {"SKILL.md": _sha256(body)},
            }
            (pack / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            loaded = skills.load_pack("ops", root)
            self.assertEqual(loaded.agent, "ops")
            self.assertEqual(loaded.index, "# Ops\n")


if __name__ == "__main__":
    unittest.main()
