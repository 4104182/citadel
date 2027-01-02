from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

import sys
import types

if "prometheus_client" not in sys.modules:
    prom = types.ModuleType("prometheus_client")
    prom.__path__ = []

    class _Metric:
        def __init__(self, *args, **kwargs):
            pass

        def labels(self, *args, **kwargs):
            return self

        def inc(self, *args, **kwargs):
            pass

        def observe(self, *args, **kwargs):
            pass

        def set(self, *args, **kwargs):
            pass

    prom.Counter = _Metric
    prom.Gauge = _Metric
    prom.Histogram = _Metric
    prom.CollectorRegistry = _Metric
    prom.generate_latest = lambda *a, **kw: b""
    prom.CONTENT_TYPE_LATEST = "text/plain"
    prom_core = types.ModuleType("prometheus_client.core")
    prom_core.CollectorRegistry = _Metric
    prom_exp = types.ModuleType("prometheus_client.exposition")
    prom_exp.CONTENT_TYPE_LATEST = "text/plain"
    prom_exp.generate_latest = lambda *a, **kw: b""
    sys.modules["prometheus_client"] = prom
    sys.modules["prometheus_client.core"] = prom_core
    sys.modules["prometheus_client.exposition"] = prom_exp

from citadel.tools import pr_text


class TestPrTextDirMode(unittest.TestCase):
    def test_enforces_0700_on_newly_created_directory_under_default_umask(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target_dir = Path(tmp) / "pr-text-new"
            prev_env = os.environ.get(pr_text.DIRECTORY_ENV)
            prev_umask = os.umask(0o022)
            os.environ[pr_text.DIRECTORY_ENV] = str(target_dir)
            try:
                path = pr_text.write(tool="open_remediation_pr", run_id="run-1", body="secret")
                self.assertEqual(stat.S_IMODE(target_dir.stat().st_mode), pr_text.PRIVATE_DIR)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), pr_text.PRIVATE_FILE)
            finally:
                os.umask(prev_umask)
                if prev_env is None:
                    os.environ.pop(pr_text.DIRECTORY_ENV, None)
                else:
                    os.environ[pr_text.DIRECTORY_ENV] = prev_env

    def test_tightens_existing_world_readable_directory_to_0700(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target_dir = Path(tmp) / "pr-text-existing"
            target_dir.mkdir(mode=0o755)
            os.chmod(target_dir, 0o755)
            prev_env = os.environ.get(pr_text.DIRECTORY_ENV)
            os.environ[pr_text.DIRECTORY_ENV] = str(target_dir)
            try:
                pr_text.write(tool="open_remediation_pr", run_id="run-2", body="secret")
                self.assertEqual(stat.S_IMODE(target_dir.stat().st_mode), pr_text.PRIVATE_DIR)
            finally:
                if prev_env is None:
                    os.environ.pop(pr_text.DIRECTORY_ENV, None)
                else:
                    os.environ[pr_text.DIRECTORY_ENV] = prev_env


if __name__ == "__main__":
    unittest.main()
