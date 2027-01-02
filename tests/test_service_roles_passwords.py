from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1] / "docker" / "postgres" / "init" / "03-service-roles.sh"
)


def _run_script(
    *,
    keycloak: str = "kc-pass\n",
    temporal: str = "tm-pass\n",
    openfga: str = "fga-pass\n",
    pgpass: str | None = None,
) -> tuple[subprocess.CompletedProcess[str], bool]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        kc_file = tmp_path / "kc"
        tm_file = tmp_path / "tm"
        fga_file = tmp_path / "fga"
        kc_file.write_text(keycloak, encoding="utf-8")
        tm_file.write_text(temporal, encoding="utf-8")
        fga_file.write_text(openfga, encoding="utf-8")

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
        env["KEYCLOAK_DB_PASSWORD_FILE"] = str(kc_file)
        env["TEMPORAL_DB_PASSWORD_FILE"] = str(tm_file)
        env["OPENFGA_DB_PASSWORD_FILE"] = str(fga_file)
        env["POSTGRES_USER"] = "postgres"
        env["POSTGRES_DB"] = "citadel"
        if pgpass is not None:
            pg_file = tmp_path / "pg"
            pg_file.write_text(pgpass, encoding="utf-8")
            env["PGPASSWORD_FILE"] = str(pg_file)
        else:
            env.pop("PGPASSWORD_FILE", None)

        proc = subprocess.run(
            ["bash", str(SCRIPT)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        return proc, marker.exists()


class ServiceRolesPasswordsTests(unittest.TestCase):
    def test_valid_passwords_invoke_psql(self) -> None:
        proc, called = _run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(called)

    def test_empty_keycloak_password_is_rejected(self) -> None:
        proc, called = _run_script(keycloak="")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("KEYCLOAK_DB_PASSWORD", proc.stderr)

    def test_whitespace_temporal_password_is_rejected(self) -> None:
        proc, called = _run_script(temporal="   \n")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("TEMPORAL_DB_PASSWORD", proc.stderr)

    def test_empty_openfga_password_is_rejected(self) -> None:
        proc, called = _run_script(openfga="")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("OPENFGA_DB_PASSWORD", proc.stderr)

    def test_empty_pgpassword_file_is_rejected(self) -> None:
        proc, called = _run_script(pgpass="\n")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(called)
        self.assertIn("PGPASSWORD", proc.stderr)


if __name__ == "__main__":
    unittest.main()
