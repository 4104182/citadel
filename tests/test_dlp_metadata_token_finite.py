from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_dlp() -> types.ModuleType:
    """Load citadel.dlp directly without requiring prometheus_client."""
    mod_name = "citadel_dlp_under_test"
    if mod_name in sys.modules:
        return sys.modules[mod_name]

    created_stubs: list[str] = []

    def _ensure_stub(name: str, module: types.ModuleType) -> None:
        if name not in sys.modules:
            sys.modules[name] = module
            created_stubs.append(name)

    citadel_pkg = types.ModuleType("citadel")
    citadel_pkg.__path__ = [str(_SRC_ROOT / "citadel")]  # type: ignore[attr-defined]
    _ensure_stub("citadel", citadel_pkg)

    metrics_stub = types.ModuleType("citadel.metrics")
    metrics_stub.dlp_block = lambda *args, **kwargs: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.metrics", metrics_stub)

    spec = importlib.util.spec_from_file_location(mod_name, _SRC_ROOT / "citadel" / "dlp.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        for name in reversed(created_stubs):
            sys.modules.pop(name, None)

    return mod


dlp = _load_dlp()


class DlpMetadataTokenFiniteTests(unittest.TestCase):
    def test_non_finite_values_are_not_metadata_tokens(self) -> None:
        for candidate in ("owner=nan", "owner=NaN", "author=inf", "user=-inf", "id=Infinity"):
            with self.subTest(candidate=candidate):
                self.assertFalse(dlp._is_metadata_token(candidate))
                self.assertTrue(dlp._is_name(candidate))

    def test_finite_numeric_metadata_tokens_still_suppressed(self) -> None:
        for candidate in ("score=0.000", "score=0.85", "rank=-1", "model.score=42"):
            with self.subTest(candidate=candidate):
                self.assertTrue(dlp._is_metadata_token(candidate))
                self.assertFalse(dlp._is_name(candidate))


if __name__ == "__main__":
    unittest.main()
