"""Regression tests for docker_ps error handling, tenant validation, and atomic writes in scripts/knowledge-sync.py."""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        "knowledge_sync_hardening_test",
        _ROOT / "scripts" / "knowledge-sync.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


ks = _load_script()


class KnowledgeSyncHardeningTests(unittest.TestCase):
    def test_docker_ps_converts_timeout_and_oserror_to_system_exit(self) -> None:
        with mock.patch.object(ks.shutil, "which", return_value="/usr/bin/docker"):
            with mock.patch.object(
                ks.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(cmd=["docker", "ps"], timeout=30),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    ks.docker_ps()
                self.assertIn("docker ps failed", str(ctx.exception))

            with mock.patch.object(ks.subprocess, "run", side_effect=PermissionError("denied")):
                with self.assertRaises(SystemExit) as ctx:
                    ks.docker_ps()
                self.assertIn("docker ps failed", str(ctx.exception))

    def test_main_rejects_empty_flag_or_unsafe_tenant(self) -> None:
        for bad_tenant in ("", "   ", "-x", "--prune", "../evil", "lab/a", "lab a", "lab\n"):
            with self.subTest(bad_tenant=bad_tenant):
                with mock.patch.object(ks, "docker_ps") as mock_ps:
                    with self.assertRaises(SystemExit):
                        ks.main(["--tenant", bad_tenant, "--skip-ingest"])
                    mock_ps.assert_not_called()

    def test_main_writes_inventory_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            inv = root / "knowledge" / "topology" / "host-inventory.md"
            inv.parent.mkdir(parents=True, exist_ok=True)
            inv.write_text("original", encoding="utf-8")

            with (
                mock.patch.object(ks, "ROOT", root),
                mock.patch.object(ks, "INVENTORY", inv),
                mock.patch.object(ks, "docker_ps", return_value="citadel-api-1|Up 1 minute\n"),
                mock.patch.object(ks.os, "replace", side_effect=OSError("disk full")),
            ):
                with self.assertRaises(OSError):
                    ks.main(["--tenant", "lab-a", "--skip-ingest"])

            # Original file remains untouched on failed atomic replace and no temp file leaks.
            self.assertEqual(inv.read_text(encoding="utf-8"), "original")
            self.assertEqual(list(inv.parent.iterdir()), [inv])


if __name__ == "__main__":
    unittest.main()
