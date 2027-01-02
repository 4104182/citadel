from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "knowledge-sync.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("knowledge_sync_io_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestKnowledgeSyncAtomicWrite(unittest.TestCase):
    def test_refuses_symlink_destination(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "target.md"
            target.write_text("original", encoding="utf-8")
            link = tmp_path / "host-inventory.md"
            link.symlink_to(target)

            with (
                mock.patch.object(mod, "INVENTORY", link),
                mock.patch.object(mod, "ROOT", tmp_path),
                mock.patch.object(mod, "docker_ps", return_value="citadel-api-1|Up 1 minute\n"),
            ):
                with self.assertRaises(ValueError):
                    mod.main(["--skip-ingest"])

            self.assertEqual(target.read_text(encoding="utf-8"), "original")

    def test_writes_regular_file_atomically_and_leaves_no_temp_file(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            inventory = tmp_path / "knowledge" / "topology" / "host-inventory.md"

            with (
                mock.patch.object(mod, "INVENTORY", inventory),
                mock.patch.object(mod, "ROOT", tmp_path),
                mock.patch.object(mod, "docker_ps", return_value="citadel-api-1|Up 1 minute\n"),
            ):
                rc = mod.main(["--skip-ingest"])

            self.assertEqual(rc, 0)
            self.assertTrue(inventory.is_file())
            self.assertIn("citadel-api-1", inventory.read_text(encoding="utf-8"))
            self.assertEqual(list(inventory.parent.iterdir()), [inventory])


if __name__ == "__main__":
    unittest.main()
