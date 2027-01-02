from __future__ import annotations

import re
import unittest
from pathlib import Path

_WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def _jobs_missing_timeout(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    in_jobs = False
    current_job: str | None = None
    has_runs_on = False
    has_timeout = False
    missing: list[str] = []

    def flush() -> None:
        if current_job and has_runs_on and not has_timeout:
            missing.append(current_job)

    for line in lines:
        if re.match(r"^jobs:\s*$", line):
            in_jobs = True
            continue
        if not in_jobs:
            continue
        if line and not line.startswith(" ") and not line.startswith("#"):
            flush()
            in_jobs = False
            current_job = None
            continue
        job_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if job_match:
            flush()
            current_job = job_match.group(1)
            has_runs_on = False
            has_timeout = False
            continue
        if current_job:
            if re.match(r"^    runs-on:", line):
                has_runs_on = True
            m_to = re.match(r"^    timeout-minutes:\s*(\d+)\s*$", line)
            if m_to and 1 <= int(m_to.group(1)) <= 60:
                has_timeout = True
    flush()
    return missing


class WorkflowTimeoutsTests(unittest.TestCase):
    def test_all_runs_on_jobs_define_bounded_timeout_minutes(self) -> None:
        files = sorted(_WORKFLOWS.glob("*.yml")) + sorted(_WORKFLOWS.glob("*.yaml"))
        self.assertTrue(files, "no workflow files found")
        failures: dict[str, list[str]] = {}
        for wf in files:
            missing = _jobs_missing_timeout(wf)
            if missing:
                failures[wf.name] = missing
        self.assertEqual(failures, {}, f"jobs missing bounded timeout-minutes: {failures}")


if __name__ == "__main__":
    unittest.main()
