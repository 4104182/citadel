from __future__ import annotations

import importlib
import sys
import types
import unittest


def _install_metrics_stub() -> None:
    if "citadel.metrics" in sys.modules:
        return
    try:
        import prometheus_client  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    metrics = types.ModuleType("citadel.metrics")
    metrics.dlp_block = lambda *_a, **_kw: None  # type: ignore[attr-defined]
    sys.modules["citadel.metrics"] = metrics


_install_metrics_stub()
dlp = importlib.import_module("citadel.dlp")


class TestDlpSpanScoreValidation(unittest.TestCase):
    def test_spans_reject_nonfinite_scores(self) -> None:
        for bad in (float("nan"), float("inf"), float("-inf")):
            payload = [{"start": 0, "end": 5, "entity_type": "PERSON", "score": bad}]
            with self.assertRaises(dlp.DlpUnavailable):
                dlp._spans(payload, text_length=10)

    def test_spans_accept_finite_numeric_scores(self) -> None:
        payload = [{"start": 0, "end": 5, "entity_type": "PERSON", "score": 0.85}]
        self.assertEqual(dlp._spans(payload, text_length=10), [(0, 5, "PERSON", 0.85)])


if __name__ == "__main__":
    unittest.main()
