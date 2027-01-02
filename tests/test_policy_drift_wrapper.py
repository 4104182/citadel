from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "policy-drift.sh"


def _write_exec(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _run_wrapper(
    *,
    has_sops: bool = True,
    env_content: str | None = "KEY=val\n",
    sops_exit: int = 0,
) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        scripts_dir = root / "scripts"
        scripts_dir.mkdir()
        local_script = scripts_dir / "policy-drift.sh"
        _write_exec(local_script, SCRIPT.read_text(encoding="utf-8"))

        if env_content is not None:
            sec = root / "secrets"
            sec.mkdir()
            (sec / "citadel.env").write_text(env_content, encoding="utf-8")

        bin_dir = root / "bin"
        bin_dir.mkdir()
        if has_sops:
            _write_exec(bin_dir / "sops", f"#!/usr/bin/env bash\nexit {sops_exit}\n")

        env = os.environ.copy()
        # Keep only our stub bin dir so host sops cannot interfere
        env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

        return subprocess.run(
            ["bash", str(local_script)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )


class PolicyDriftWrapperTests(unittest.TestCase):
    def test_propagates_clean_exit_0(self) -> None:
        proc = _run_wrapper(sops_exit=0)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_propagates_drift_exit_1(self) -> None:
        proc = _run_wrapper(sops_exit=1)
        self.assertEqual(proc.returncode, 1, proc.stderr)

    def test_missing_sops_exits_2(self) -> None:
        proc = _run_wrapper(has_sops=False)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("sops", proc.stderr)

    def test_missing_secrets_file_exits_2(self) -> None:
        proc = _run_wrapper(env_content=None)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("secrets/citadel.env", proc.stderr)

    def test_empty_secrets_file_exits_2(self) -> None:
        proc = _run_wrapper(env_content="")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("secrets/citadel.env", proc.stderr)


if __name__ == "__main__":
    unittest.main()
