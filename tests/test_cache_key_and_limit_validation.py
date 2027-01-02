"""Regression tests for CacheKey, candidate limit, and tenant checks in citadel.cache."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from typing import Any

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_cache() -> types.ModuleType:
    mod_name = "citadel_cache_key_limit_test"
    saved: dict[str, types.ModuleType | None] = {}
    names = (
        "psycopg",
        "psycopg.types",
        "psycopg.types.json",
        "citadel",
        "citadel.db",
        "citadel.retrieval",
        "citadel.retrieval.errors",
        mod_name,
    )
    for name in names:
        saved[name] = sys.modules.get(name)
    try:
        psycopg_stub = types.ModuleType("psycopg")
        psycopg_stub.Error = RuntimeError  # type: ignore[attr-defined]
        psycopg_types = types.ModuleType("psycopg.types")
        psycopg_json = types.ModuleType("psycopg.types.json")
        psycopg_json.Jsonb = lambda value: value  # type: ignore[attr-defined]

        citadel_pkg = types.ModuleType("citadel")
        citadel_pkg.__path__ = [str(_SRC_ROOT / "citadel")]  # type: ignore[attr-defined]
        db_stub = types.ModuleType("citadel.db")
        db_stub.tenant_connection = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        retrieval_pkg = types.ModuleType("citadel.retrieval")
        retrieval_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "retrieval")]  # type: ignore[attr-defined]
        errors_stub = types.ModuleType("citadel.retrieval.errors")
        errors_stub.RetrievalUnavailable = RuntimeError  # type: ignore[attr-defined]

        sys.modules["psycopg"] = psycopg_stub
        sys.modules["psycopg.types"] = psycopg_types
        sys.modules["psycopg.types.json"] = psycopg_json
        sys.modules["citadel"] = citadel_pkg
        sys.modules["citadel.db"] = db_stub
        sys.modules["citadel.retrieval"] = retrieval_pkg
        sys.modules["citadel.retrieval.errors"] = errors_stub

        spec = importlib.util.spec_from_file_location(mod_name, _SRC_ROOT / "citadel" / "cache.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


cache = _load_cache()


def _valid_key_kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "tenant_id": "lab-a",
        "entitlement_hash": "ent-1",
        "agent_id": "docs",
        "prompt_pack_version": "v1",
        "model_version": "m1",
        "tool_context_version": "tc1",
        "policy_version": "p1",
        "authorization_model_id": "authz1",
    }
    base.update(overrides)
    return base


class TestCacheKeyAndLimitValidation(unittest.TestCase):
    def test_valid_cache_key_accepted(self) -> None:
        key = cache.CacheKey(**_valid_key_kwargs())
        self.assertTrue(key.partition().startswith("sha256:"))

    def test_cache_key_rejects_whitespace_and_non_string_fields(self) -> None:
        for bad in ("   ", "\t", 123, True):
            with self.subTest(tenant_id=bad):
                with self.assertRaises(ValueError):
                    cache.CacheKey(**_valid_key_kwargs(tenant_id=bad))
            with self.subTest(policy_version=bad):
                with self.assertRaises(ValueError):
                    cache.CacheKey(**_valid_key_kwargs(policy_version=bad))

    def test_in_memory_candidates_rejects_non_positive_or_bool_limit(self) -> None:
        store = cache.InMemoryCacheStore()
        store.put(
            cache.CacheEntry(
                tenant_id="lab-a",
                partition_key="pk",
                prompt_digest="d1",
                answer="a1",
                answer_model="m1",
                model_alias="alias",
                embedding=(1.0, 0.0),
                embedding_model="e1",
                created_at=10.0,
                expires_at=100.0,
            )
        )
        for bad_limit in (-1, 0, True, False):
            with self.subTest(limit=bad_limit):
                with self.assertRaises(ValueError):
                    store.candidates(tenant_id="lab-a", partition_key="pk", now=20.0, limit=bad_limit)

    def test_connection_rejects_whitespace_tenant_id(self) -> None:
        with self.assertRaises(cache.CacheUnavailable):
            with cache._connection("unused", "   "):
                pass


if __name__ == "__main__":
    unittest.main()
