from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_cache() -> types.ModuleType:
    """Load citadel.cache directly without requiring optional packages."""
    mod_name = "citadel_cache_cosine_under_test"
    if mod_name in sys.modules:
        return sys.modules[mod_name]

    created_stubs: list[str] = []

    def _ensure_stub(name: str, module: types.ModuleType) -> None:
        if name not in sys.modules:
            sys.modules[name] = module
            created_stubs.append(name)

    psycopg_stub = types.ModuleType("psycopg")
    psycopg_types = types.ModuleType("psycopg.types")
    psycopg_json = types.ModuleType("psycopg.types.json")
    psycopg_json.Jsonb = lambda value: value  # type: ignore[attr-defined]
    _ensure_stub("psycopg", psycopg_stub)
    _ensure_stub("psycopg.types", psycopg_types)
    _ensure_stub("psycopg.types.json", psycopg_json)

    citadel_pkg = types.ModuleType("citadel")
    citadel_pkg.__path__ = [str(_SRC_ROOT / "citadel")]  # type: ignore[attr-defined]
    _ensure_stub("citadel", citadel_pkg)

    db_stub = types.ModuleType("citadel.db")
    db_stub.tenant_connection = lambda *args, **kwargs: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.db", db_stub)

    retrieval_pkg = types.ModuleType("citadel.retrieval")
    retrieval_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "retrieval")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval", retrieval_pkg)

    errors_stub = types.ModuleType("citadel.retrieval.errors")
    errors_stub.RetrievalUnavailable = RuntimeError  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.errors", errors_stub)

    spec = importlib.util.spec_from_file_location(
        mod_name,
        _SRC_ROOT / "citadel" / "cache.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        for name in reversed(created_stubs):
            sys.modules.pop(name, None)

    return mod


cache = _load_cache()


class CacheCosineNonFiniteTests(unittest.TestCase):
    def test_valid_vectors_return_expected_cosine(self) -> None:
        self.assertAlmostEqual(cache.cosine([1.0, 0.0], [1.0, 0.0]), 1.0)
        self.assertAlmostEqual(cache.cosine([1.0, 0.0], [0.0, 1.0]), 0.0)

    def test_nan_vector_returns_zero(self) -> None:
        self.assertEqual(cache.cosine([float("nan"), 1.0], [1.0, 0.0]), 0.0)

    def test_inf_vector_returns_zero(self) -> None:
        self.assertEqual(cache.cosine([float("inf"), 1.0], [1.0, 0.0]), 0.0)

    def test_overflow_squares_returns_zero(self) -> None:
        self.assertEqual(cache.cosine([1e200, 1.0], [1e200, 1.0]), 0.0)


if __name__ == "__main__":
    unittest.main()
