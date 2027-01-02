"""Regression tests for TupleDrift dataclass and _reject_json_constant in policy.drift."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "policy" / "drift.py"


def _ensure_stub(name: str, **attrs: object) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


_ensure_stub("openfga_sdk", )
_ensure_stub("openfga_sdk.client", )
_ensure_stub("openfga_sdk.client.models", ClientTuple=object)
_ensure_stub("citadel")
_ensure_stub("citadel.net", open_url=object())
_ensure_stub("citadel.policy", PolicyError=Exception, bootstrap=types.SimpleNamespace())
_ensure_stub("citadel.policy.openfga", auth_headers=object(), resolve_store_id=object())

_SPEC = importlib.util.spec_from_file_location("citadel_policy_drift_test_td", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

TupleDrift = _MOD.TupleDrift
_reject_json_constant = _MOD._reject_json_constant


class TestPolicyDriftTupleDriftDataclass(unittest.TestCase):
    def test_tuple_drift_is_frozen_dataclass(self) -> None:
        missing = (("user:a", "member", "tenant:t"),)
        unexpected = (("user:b", "member", "tenant:t"),)
        drift = TupleDrift(missing=missing, unexpected=unexpected)
        self.assertEqual(drift.missing, missing)
        self.assertEqual(drift.unexpected, unexpected)
        self.assertEqual(drift, TupleDrift(missing=missing, unexpected=unexpected))
        with self.assertRaises(AttributeError):
            drift.missing = ()  # type: ignore[misc]

    def test_reject_json_constant_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            _reject_json_constant("NaN")


if __name__ == "__main__":
    unittest.main()
