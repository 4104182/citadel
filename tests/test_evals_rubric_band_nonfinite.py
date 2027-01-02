"""Regression tests for non-finite kappa values in evals.rubric.band()."""

from __future__ import annotations

import importlib.util
import math
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "evals" / "rubric.py"


def _ensure_stub(name: str, **attrs: object) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


_ensure_stub("citadel")
_ensure_stub("citadel.evals")
_ensure_stub("citadel.evals.graders", Grade=object)
_ensure_stub("citadel.evals.schema", Case=object)
_ensure_stub("citadel.tools")
_ensure_stub("citadel.tools.bounds", DEFAULT_EVENT_LIMIT=8192, bound=object())

_SPEC = importlib.util.spec_from_file_location("citadel_evals_rubric_test_band", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

band = _MOD.band


class TestRubricBandNonFinite(unittest.TestCase):
    def test_finite_bands_unchanged(self) -> None:
        self.assertEqual(band(0.85), ("almost perfect", True))
        self.assertEqual(band(0.61), ("substantial", True))
        self.assertEqual(band(0.45), ("moderate", False))
        self.assertEqual(band(0.10), ("fair or worse", False))

    def test_bool_kappa_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            band(True)

    def test_nan_kappa_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            band(math.nan)

    def test_pos_inf_kappa_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            band(math.inf)

    def test_neg_inf_kappa_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            band(-math.inf)


if __name__ == "__main__":
    unittest.main()
