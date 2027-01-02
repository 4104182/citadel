from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "runner" / "start.sh"


def _write_exec(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _run_start(fake_token: str) -> tuple[subprocess.CompletedProcess[str], str]:
    with tempfile.TemporaryDirectory() as tmp:
        bin_dir = Path(tmp) / "bin"
        bin_dir.mkdir()
        marker = Path(tmp) / "docker_called.txt"

        _write_exec(
            bin_dir / "gh",
            (
                "#!/usr/bin/env bash\n"
                'if [ "${1:-}" = "auth" ]; then exit 0; fi\n'
                'printf "%s\\n" "$FAKE_GH_TOKEN"\n'
            ),
        )
        _write_exec(
            bin_dir / "docker",
            (
                "#!/usr/bin/env bash\n"
                f'printf "%s" "$RUNNER_TOKEN" > "{marker}"\n'
                "exit 0\n"
            ),
        )

        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        env["FAKE_GH_TOKEN"] = fake_token

        proc = subprocess.run(
            ["bash", str(SCRIPT)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        called_with = marker.read_text(encoding="utf-8") if marker.exists() else ""
        return proc, called_with


class RunnerStartTokenTests(unittest.TestCase):
    def test_valid_token_is_passed_to_docker(self) -> None:
        proc, token = _run_start("GHRT_valid_token_123")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(token, "GHRT_valid_token_123")

    def test_empty_token_is_rejected(self) -> None:
        proc, token = _run_start("")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(token, "")
        self.assertIn("registration token", proc.stderr)

    def test_literal_null_token_is_rejected(self) -> None:
        proc, token = _run_start("null")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(token, "")
        self.assertIn("registration token", proc.stderr)

    def test_whitespace_token_is_rejected(self) -> None:
        proc, token = _run_start("bad token")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(token, "")
        self.assertIn("registration token", proc.stderr)


if __name__ == "__main__":
    unittest.main()
