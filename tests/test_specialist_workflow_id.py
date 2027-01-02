from __future__ import annotations

import asyncio
import sys
import types
import unittest
from dataclasses import dataclass
from unittest.mock import patch


def _ensure_temporalio_stub() -> None:
    if "temporalio" in sys.modules:
        return
    temporalio = types.ModuleType("temporalio")
    workflow = types.ModuleType("temporalio.workflow")
    common = types.ModuleType("temporalio.common")
    exceptions = types.ModuleType("temporalio.exceptions")

    class _Info:
        workflow_id = "specialist-child-123"

    workflow.defn = lambda *a, **kw: (lambda cls: cls)
    workflow.run = lambda fn: fn
    workflow.signal = lambda *a, **kw: (lambda fn: fn)
    workflow.info = lambda: _Info()

    async def _wait_condition(cond, timeout=None):
        return cond()

    async def _execute_activity(*args, **kwargs):
        raise AssertionError("should be patched in test")

    workflow.wait_condition = _wait_condition
    workflow.execute_activity = _execute_activity

    @dataclass
    class RetryPolicy:
        maximum_attempts: int = 1

    class ActivityError(Exception):
        pass

    common.RetryPolicy = RetryPolicy
    exceptions.ActivityError = ActivityError
    temporalio.workflow = workflow
    sys.modules["temporalio"] = temporalio
    sys.modules["temporalio.workflow"] = workflow
    sys.modules["temporalio.common"] = common
    sys.modules["temporalio.exceptions"] = exceptions


_ensure_temporalio_stub()

from citadel.contracts import ApprovalDecision, PolicyOutcome, ToolCall, ToolResult  # noqa: E402
from citadel.workflows import specialist as specialist_mod  # noqa: E402


class TestSpecialistPreserveWorkflowId(unittest.TestCase):
    def test_approved_call_preserves_workflow_id_for_execute_tool(self) -> None:
        recorded: dict[str, ToolCall] = {}

        async def fake_execute_activity(name, call, **kwargs):
            recorded[name] = call
            if name == "authorize_tool":
                return PolicyOutcome(
                    outcome="requires_approval",
                    rule_id="policy.t1",
                    reason="needs approval",
                    tier="T1",
                )
            if name == "execute_tool":
                return ToolResult(status="ok", tool=call.tool, rule_id="tool.ok", detail="done")
            raise AssertionError(f"unexpected activity: {name}")

        async def fake_wait_condition(cond, timeout=None):
            wf.approve(ApprovalDecision(approved=True, approver="alice", approval_ref="apr-42", reason="ok"))

        wf = specialist_mod.SpecialistWorkflow()
        call = ToolCall(
            run_id="run-1",
            tenant_id="tenant-a",
            user_id="user-1",
            agent_id="docker",
            tool="restart_service",
            arguments={"name": "api"},
            content_flags=["untrusted_external"],
            run_token="tok-1",
            approval_ttl_seconds=60,
        )

        with (
            patch.object(specialist_mod.workflow, "execute_activity", fake_execute_activity),
            patch.object(specialist_mod.workflow, "wait_condition", fake_wait_condition),
        ):
            result = asyncio.run(wf.run(call))

        self.assertEqual(result.status, "ok")
        self.assertEqual(recorded["authorize_tool"].workflow_id, "specialist-child-123")
        self.assertEqual(recorded["execute_tool"].workflow_id, "specialist-child-123")
        self.assertEqual(recorded["execute_tool"].approval_ref, "apr-42")


if __name__ == "__main__":
    unittest.main()
