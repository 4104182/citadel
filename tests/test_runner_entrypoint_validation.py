from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "runner" / "entrypoint.sh"


def _write_exec(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _run_entrypoint(repo_url: str, token: str) -> tuple[subprocess.CompletedProcess[str], bool]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        home = tmp_path / "runner"
        home.mkdir()
        marker = tmp_path / "config_called"

        _write_exec(
            home / "config.sh",
            f"#!/bin/sh\ntouch '{marker}'\nexit 0\n",
        )
        _write_exec(home / "run.sh", "#!/bin/sh\nexit 0\n")

        patched = SCRIPT.read_text(encoding="utf-8").replace(
            "cd /home/runner", f"cd '{home}'", 1
        )
        local_script = tmp_path / "entrypoint.sh"
        _write_exec(local_script, patched)

        env = os.environ.copy()
        env["RUNNER_REPO_URL"] = repo_url
        env["RUNNER_TOKEN"] = token

        proc = subprocess.run(
            ["sh", str(local_script)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        return proc, marker.exists()


class RunnerEntrypointValidationTests(unittest.TestCase):
    def test_valid_https_url_and_token_runs_config(self) -> None:
        proc, called = _run_entrypoint("https://github.com/4104182/citadel", "GHRT_abc123")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(called)

    def test_non_https_repo_url_is_rejected(self) -> None:
        proc, called = _run_entrypoint("http://github.com/4104182/citadel", "GHRT_abc123")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("RUNNER_REPO_URL", proc.stderr)

    def test_repo_url_with_whitespace_is_rejected(self) -> None:
        proc, called = _run_entrypoint("https://github.com/4104182/citadel extra", "GHRT_abc123")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("RUNNER_REPO_URL", proc.stderr)

    def test_null_token_is_rejected(self) -> None:
        proc, called = _run_entrypoint("https://github.com/4104182/citadel", "null")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("RUNNER_TOKEN", proc.stderr)

    def test_whitespace_token_is_rejected(self) -> None:
        proc, called = _run_entrypoint("https://github.com/4104182/citadel", "bad token")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("RUNNER_TOKEN", proc.stderr)


if __name__ == "__main__":
    unittest.main()
