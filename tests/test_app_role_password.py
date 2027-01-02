from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "docker" / "postgres" / "init" / "02-app-role.sh"


def _run_script(password_content: str) -> tuple[subprocess.CompletedProcess[str], bool]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        pw_file = tmp_path / "citadel_db_password"
        pw_file.write_text(password_content, encoding="utf-8")

        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        marker = tmp_path / "psql_called"
        psql = bin_dir / "psql"
        psql.write_text(
            f"#!/usr/bin/env bash\ntouch '{marker}'\ncat >/dev/null\nexit 0\n",
            encoding="utf-8",
        )
        psql.chmod(psql.stat().st_mode | stat.S_IXUSR)

        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        env["CITADEL_DB_PASSWORD_FILE"] = str(pw_file)
        env["POSTGRES_USER"] = "postgres"
        env["POSTGRES_DB"] = "citadel"

        proc = subprocess.run(
            ["bash", str(SCRIPT)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        return proc, marker.exists()


class AppRolePasswordTests(unittest.TestCase):
    def test_valid_password_invokes_psql(self) -> None:
        proc, called = _run_script("s3cr3t-password\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(called)

    def test_empty_password_file_is_rejected(self) -> None:
        proc, called = _run_script("")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("CITADEL_DB_PASSWORD", proc.stderr)

    def test_whitespace_only_password_file_is_rejected(self) -> None:
        proc, called = _run_script("   \n")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("CITADEL_DB_PASSWORD", proc.stderr)


if __name__ == "__main__":
    unittest.main()
