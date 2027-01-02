from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "post-deploy-check.sh"


def _write_exec(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _run_check(env_content: str | None) -> tuple[subprocess.CompletedProcess[str], bool]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        secrets_dir = tmp_path / "secrets"
        secrets_dir.mkdir()
        if env_content is not None:
            (secrets_dir / "citadel.env").write_text(env_content, encoding="utf-8")

        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        marker = tmp_path / "uv_called"
        _write_exec(bin_dir / "sops", "#!/usr/bin/env bash\nexit 0\n")
        _write_exec(
            bin_dir / "uv",
            f"#!/usr/bin/env bash\ntouch '{marker}'\nexit 0\n",
        )

        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        env["CITADEL_SECRETS_DIR"] = str(secrets_dir)

        proc = subprocess.run(
            ["bash", str(SCRIPT)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        return proc, marker.exists()


class PostDeployCheckTests(unittest.TestCase):
    def test_non_empty_secrets_file_runs_pytest(self) -> None:
        proc, called = _run_check("KEY=value\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(called)
        self.assertIn("drift verdict path ok", proc.stdout)

    def test_missing_secrets_file_fails_before_pytest(self) -> None:
        proc, called = _run_check(None)
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("post-deploy: FAILED", proc.stderr)

    def test_empty_secrets_file_fails_before_pytest(self) -> None:
        proc, called = _run_check("")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("post-deploy: FAILED", proc.stderr)


if __name__ == "__main__":
    unittest.main()
