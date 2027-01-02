"""Regression tests for UUID validation in scripts/debug-run.py ledger()."""

from __future__ import annotations

import importlib.util
import unittest
import uuid
from pathlib import Path
from unittest import mock


def _load_debug_run():
    path = Path(__file__).resolve().parents[1] / "scripts" / "debug-run.py"
    spec = importlib.util.spec_from_file_location("debug_run_ledger_uuid_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestDebugRunLedgerUuid(unittest.TestCase):
    def test_rejects_sql_injection_and_malformed_run_id(self) -> None:
        mod = _load_debug_run()
        for bad in ("' OR '1'='1", "x'; DROP TABLE runs; --", "not-a-uuid", ""):
            with self.subTest(bad=bad):
                with mock.patch.object(mod, "compose") as mock_compose:
                    with self.assertRaises(ValueError):
                        mod.ledger(bad)
                    mock_compose.assert_not_called()

    def test_canonicalizes_valid_uuid_before_query(self) -> None:
        mod = _load_debug_run()
        raw_uuid = "abcdef01-2345-6789-abcd-ef0123456789"
        upper_uuid = raw_uuid.upper()
        with mock.patch.object(mod, "compose", return_value="null\n[]\n") as mock_compose:
            row, events = mod.ledger(upper_uuid)
        self.assertIsNone(row)
        self.assertEqual(events, [])
        stdin = mock_compose.call_args.kwargs["stdin"]
        self.assertIn(f"'{str(uuid.UUID(raw_uuid))}'", stdin)
        self.assertNotIn(f"'{upper_uuid}'", stdin)


if __name__ == "__main__":
    unittest.main()
