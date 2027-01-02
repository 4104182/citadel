"""Regression tests for non-blocking, nofollow manifest reads in citadel.skills."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from citadel import skills


class SkillsManifestNoFollowTests(unittest.TestCase):
    def test_load_pack_rejects_fifo_manifest_nonblocking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "demo"
            pack.mkdir()
            os.mkfifo(pack / skills.MANIFEST)
            with self.assertRaises(skills.SkillPackError):
                skills.load_pack("demo", root)

    def test_write_manifests_rejects_fifo_manifest_nonblocking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "demo"
            pack.mkdir()
            os.mkfifo(pack / skills.MANIFEST)
            with self.assertRaises(skills.SkillPackError):
                skills.write_manifests(root)

    def test_load_pack_reads_valid_manifest_and_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "demo"
            pack.mkdir()
            (pack / skills.INDEX).write_text("# Demo\nHello.\n", encoding="utf-8")
            written = skills.write_manifests(root)
            self.assertEqual(len(written), 1)
            loaded = skills.load_pack("demo", root)
            self.assertEqual(loaded.agent, "demo")
            self.assertEqual(loaded.index, "# Demo\nHello.\n")


if __name__ == "__main__":
    unittest.main()
