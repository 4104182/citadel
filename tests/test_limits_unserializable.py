"""Regression tests for unserializable values in citadel.limits._bounded_arguments."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _ensure_stub(name: str, attrs: dict[str, object] | None = None) -> None:
    if name in sys.modules:
        return
    try:
        if importlib.util.find_spec(name) is not None:
            return
    except (ImportError, ValueError):
        pass
    mod = types.ModuleType(name)
    for key, val in (attrs or {}).items():
        setattr(mod, key, val)
    sys.modules[name] = mod


def _load_limits():
    _ensure_stub("pydantic", {"AfterValidator": lambda fn: fn})
    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "limits.py"
    spec = importlib.util.spec_from_file_location("citadel_limits_unserializable_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestLimitsUnserializableArguments(unittest.TestCase):
    def test_accepts_valid_bounded_dict(self) -> None:
        limits = _load_limits()
        payload = {"msg": "hello", "count": 3}
        self.assertEqual(limits._bounded_arguments(payload), payload)

    def test_rejects_oversized_arguments(self) -> None:
        limits = _load_limits()
        with self.assertRaises(ValueError):
            limits._bounded_arguments({"msg": "a" * limits.MAX_ARGUMENTS_BYTES})

    def test_rejects_unserializable_arguments_as_value_error(self) -> None:
        limits = _load_limits()
        for bad in ({"x": object()}, {"x": {1, 2}}, {"x": b"bytes"}):
            with self.subTest(bad=type(bad["x"]).__name__):
                with self.assertRaises(ValueError):
                    limits._bounded_arguments(bad)


if __name__ == "__main__":
    unittest.main()
