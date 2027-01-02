from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "worktree-prune.sh"


class TestWorktreePruneArgs(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_missing_min_age_value_exits_2_with_message(self) -> None:
        proc = self._run("--no-fetch", "--min-age")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--min-age", proc.stderr)

    def test_invalid_min_age_values_exit_2_with_message(self) -> None:
        for bad in ("abc", "-5", ""):
            with self.subTest(min_age=bad):
                proc = self._run("--no-fetch", f"--min-age={bad}")
                self.assertEqual(proc.returncode, 2)
                self.assertIn("--min-age", proc.stderr)

    def test_valid_min_age_dry_run_succeeds(self) -> None:
        proc = self._run("--dry-run", "--no-fetch", "--min-age=0")
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
