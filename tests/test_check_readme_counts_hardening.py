import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check-readme-counts.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("check_readme_counts_mod", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


mod = _load_module()


class TestCheckReadmeCountsHardening(unittest.TestCase):
    def test_parse_services_strips_inline_comment_from_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            compose = Path(tmp) / "compose.yaml"
            compose.write_text(
                "services:\n"
                "  init:\n"
                '    restart: "no"  # one-shot job\n'
                "  api:\n"
                "    restart: unless-stopped # keep running\n",
                encoding="utf-8",
            )
            services = mod.parse_services(compose)
            self.assertEqual(services["init"].restart, "no")
            self.assertEqual(services["api"].restart, "unless-stopped")

    def test_collected_tests_raises_system_exit_on_timeout_and_oserror(self):
        for exc in (subprocess.TimeoutExpired(["pytest"], 60), FileNotFoundError("python")):
            with mock.patch.object(mod.subprocess, "run", side_effect=exc):
                with self.assertRaises(SystemExit) as ctx:
                    mod.collected_tests()
                self.assertIn("pytest collection failed", str(ctx.exception))

    def test_main_returns_1_on_missing_compose_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(mod, "ROOT", Path(tmp)):
                with mock.patch.object(sys, "argv", ["check-readme-counts.py"]):
                    self.assertEqual(mod.main(), 1)

    def test_main_returns_1_on_unreadable_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "compose.yaml").write_text(
                "services:\n  api:\n    healthcheck:\n      test: []\n",
                encoding="utf-8",
            )
            (root / "README.md").write_bytes(b"\xff\xfe\x00\x01")
            with mock.patch.object(mod, "ROOT", root):
                with mock.patch.object(mod, "collected_tests", return_value=1):
                    with mock.patch.object(sys, "argv", ["check-readme-counts.py"]):
                        self.assertEqual(mod.main(), 1)


if __name__ == "__main__":
    unittest.main()
