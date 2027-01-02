from __future__ import annotations

import sys
import types
import unittest
from dataclasses import dataclass


def _ensure_temporalio_stub() -> None:
    if "temporalio" in sys.modules:
        return
    temp = types.ModuleType("temporalio")
    wf = types.ModuleType("temporalio.workflow")
    common = types.ModuleType("temporalio.common")
    exc = types.ModuleType("temporalio.exceptions")

    wf.defn = lambda *a, **kw: (lambda cls: cls)
    wf.run = lambda fn: fn
    wf.signal = lambda *a, **kw: (lambda fn: fn)
    wf.ParentClosePolicy = types.SimpleNamespace(ABANDON="ABANDON")

    @dataclass
    class RetryPolicy:
        maximum_attempts: int = 1

    class ActivityError(Exception):
        pass

    common.RetryPolicy = RetryPolicy
    exc.ActivityError = ActivityError
    temp.workflow = wf
    sys.modules["temporalio"] = temp
    sys.modules["temporalio.workflow"] = wf
    sys.modules["temporalio.common"] = common
    sys.modules["temporalio.exceptions"] = exc


_ensure_temporalio_stub()

from citadel.workflows.orchestrator import RunAnswer  # noqa: E402


class TestRunAnswerFromOutput(unittest.TestCase):
    def test_handles_none_or_string_citation_ids(self) -> None:
        self.assertEqual(RunAnswer.from_output({"citation_ids": None}).citation_ids, ())
        self.assertEqual(RunAnswer.from_output({"citation_ids": "abc"}).citation_ids, ())
        self.assertEqual(RunAnswer.from_output({"citation_ids": 123}).citation_ids, ())

    def test_handles_none_answer(self) -> None:
        self.assertEqual(RunAnswer.from_output({"answer": None}).text, "")

    def test_preserves_valid_list_citation_ids_and_answer(self) -> None:
        ans = RunAnswer.from_output({"answer": "ok", "citation_ids": ["c1", "c2"]})
        self.assertEqual(ans.text, "ok")
        self.assertEqual(ans.citation_ids, ("c1", "c2"))


if __name__ == "__main__":
    unittest.main()
