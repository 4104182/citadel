"""Regression tests for secret mount detection in scripts/reconcile-mounts.py."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load_reconcile_mounts():
    path = Path(__file__).resolve().parents[1] / "scripts" / "reconcile-mounts.py"
    spec = importlib.util.spec_from_file_location("reconcile_mounts_secrets_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _container(source: str) -> dict[str, object]:
    return {
        "Config": {"Labels": {"com.docker.compose.project.working_dir": "/old/wt"}},
        "State": {"Running": True},
        "Mounts": [{"Type": "bind", "Source": source}],
    }


class TestReconcileMountsSecrets(unittest.TestCase):
    def test_detects_direct_secret_file(self) -> None:
        mod = _load_reconcile_mounts()
        self.assertTrue(mod._keeps_another_checkouts_secrets(_container("/old/wt/secrets/db_dsn"), "/old/wt"))

    def test_detects_nested_dir_and_unnormalized_secret_mounts(self) -> None:
        mod = _load_reconcile_mounts()
        for source in (
            "/old/wt/secrets/sub/api_key",
            "/old/wt/secrets",
            "/old/wt/other/../secrets/db_dsn",
        ):
            with self.subTest(source=source):
                self.assertTrue(mod._keeps_another_checkouts_secrets(_container(source), "/old/wt"))

    def test_ignores_unrelated_and_empty_mounts(self) -> None:
        mod = _load_reconcile_mounts()
        for source in ("/old/wt/data/app.db", "/old/wt/secrets_backup/file", ""):
            with self.subTest(source=source):
                self.assertFalse(mod._keeps_another_checkouts_secrets(_container(source), "/old/wt"))


if __name__ == "__main__":
    unittest.main()
