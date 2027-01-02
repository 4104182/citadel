from __future__ import annotations

import unittest

from citadel.contracts import UNTRUSTED
from citadel.workflows.payloads import TOOL_TURN_CHARS, tool_turn


class TestToolTurnBudget(unittest.TestCase):
    def test_negative_budget_does_not_leak_detail_via_negative_slice(self) -> None:
        long_requested = "a" * TOOL_TURN_CHARS
        long_detail = "SECRET_PAYLOAD_" * 500
        turn = tool_turn({"detail": long_detail, "content_flags": [UNTRUSTED]}, requested=long_requested)
        self.assertEqual(turn["role"], "user")
        self.assertNotIn("SECRET_PAYLOAD_", turn["content"])
        self.assertTrue(turn["content"].endswith("] "))

    def test_exact_zero_budget_omits_detail(self) -> None:
        prefix_len = len(tool_turn({"detail": ""}, requested="")["content"])
        # _request_note adds "platform: the previous turn requested <req> and it returned the block below. " (79 chars)
        note_overhead = len(tool_turn({"detail": ""}, requested="x")["content"]) - prefix_len - 1
        requested = "r" * (TOOL_TURN_CHARS - prefix_len - note_overhead)
        turn = tool_turn({"detail": "should_not_appear"}, requested=requested)
        self.assertEqual(len(turn["content"]), TOOL_TURN_CHARS)
        self.assertNotIn("should_not_appear", turn["content"])

    def test_normal_budget_truncates_to_tool_turn_chars(self) -> None:
        turn = tool_turn({"detail": "z" * (TOOL_TURN_CHARS * 2)}, requested="fetch_page")
        self.assertEqual(len(turn["content"]), TOOL_TURN_CHARS)
        self.assertTrue(turn["content"].startswith("platform: the previous turn requested fetch_page"))
        self.assertTrue(turn["content"].endswith("zzz"))


if __name__ == "__main__":
    unittest.main()
