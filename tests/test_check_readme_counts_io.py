from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "check-readme-counts.py"


def _load_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("check_readme_counts_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


crc = _load_module()


class CheckReadmeCountsIoTests(unittest.TestCase):
    def test_parse_services_reads_regular_compose(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "compose.yaml"
            path.write_text("services:\n  api:\n    restart: unless-stopped\n", encoding="utf-8")
            services = crc.parse_services(path)
            self.assertIn("api", services)
            self.assertEqual(services["api"].restart, "unless-stopped")

    def test_parse_services_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "real.yaml"
            target.write_text("services:\n  api:\n    restart: always\n", encoding="utf-8")
            link = Path(tmp) / "compose.yaml"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                crc.parse_services(link)

    def test_parse_services_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "compose.yaml"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                crc.parse_services(fifo)

    def test_parse_services_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "compose.yaml"
            big.write_bytes(b" " * (crc.MAX_TEXT_BYTES + 1))
            with self.assertRaises(ValueError):
                crc.parse_services(big)


if __name__ == "__main__":
    unittest.main()
