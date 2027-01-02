"""Regression tests for non-string inspect() input and non-finite span scores in citadel.dlp."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"


def _load_dlp() -> types.ModuleType:
    saved = {name: sys.modules.get(name) for name in ("citadel", "citadel.metrics")}
    try:
        pkg = types.ModuleType("citadel")
        pkg.__path__ = [str(_SRC / "citadel")]
        sys.modules["citadel"] = pkg

        metrics_stub = types.ModuleType("citadel.metrics")
        metrics_stub.dlp_block = lambda *a, **kw: None
        sys.modules["citadel.metrics"] = metrics_stub

        spec = importlib.util.spec_from_file_location(
            "citadel_dlp_validation_under_test",
            _SRC / "citadel" / "dlp.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


dlp = _load_dlp()


class DlpInputAndSpanValidationTests(unittest.TestCase):
    def test_inspect_rejects_non_string_text(self) -> None:
        for bad_text in (None, 0, b"", b"secret", [], {}):
            with self.subTest(bad_text=bad_text):
                with self.assertRaises(TypeError):
                    dlp.inspect(
                        bad_text,  # type: ignore[arg-type]
                        surface="input",
                        analyzer_url="http://presidio.local",
                        opener=lambda *a, **kw: None,
                    )

    def test_spans_rejects_non_finite_score(self) -> None:
        for bad_score in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad_score=bad_score):
                payload = [{"start": 0, "end": 5, "entity_type": "PERSON", "score": bad_score}]
                with self.assertRaises(dlp.DlpUnavailable):
                    dlp._spans(payload, text_length=10)


if __name__ == "__main__":
    unittest.main()
