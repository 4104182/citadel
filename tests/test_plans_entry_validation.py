from __future__ import annotations

import unittest

from citadel.plans import PlanError, parse_plan


class TestPlansEntryValidation(unittest.TestCase):
    def test_non_object_entries_report_node_is_not_object(self) -> None:
        with self.assertRaises(PlanError) as exc:
            parse_plan('{"nodes": [1, 2]}', candidates=frozenset({"docs"}))
        self.assertEqual(str(exc.exception), "node 0 is not an object")

    def test_non_string_reply_raises_plan_error(self) -> None:
        for bad in (None, 123, {"nodes": []}):
            with self.subTest(bad=bad), self.assertRaises(PlanError):
                parse_plan(bad, candidates=frozenset({"docs"}))  # type: ignore[arg-type]

    def test_valid_plan_still_parses(self) -> None:
        reply = (
            '{"nodes": [{"id": "step-1", "agent": "docs", '
            '"task": "answer", "depends_on": [], "when": null}]}'
        )
        plan = parse_plan(reply, candidates=frozenset({"docs"}))
        self.assertEqual(len(plan.nodes), 1)
        self.assertEqual(plan.nodes[0].id, "step-1")


if __name__ == "__main__":
    unittest.main()
