from __future__ import annotations

import importlib.util
import math
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_model_routing() -> types.ModuleType:
    """Load citadel.model_routing directly without requiring optional packages."""
    mod_name = "citadel_model_routing_under_test"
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

    dlp_stub = types.ModuleType("citadel.dlp")
    dlp_stub.DlpUnavailable = RuntimeError  # type: ignore[attr-defined]
    dlp_stub.inspect = lambda *args, **kwargs: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.dlp", dlp_stub)

    cache_stub = types.ModuleType("citadel.cache")
    cache_stub.cosine = lambda a, b: float("nan")  # type: ignore[attr-defined]
    _ensure_stub("citadel.cache", cache_stub)

    policy_pkg = types.ModuleType("citadel.policy")
    policy_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "policy")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.policy", policy_pkg)

    version_stub = types.ModuleType("citadel.policy.version")

    @dataclass(frozen=True)
    class PinnedModel:
        request: str
        reports: str

    version_stub.PinnedModel = PinnedModel  # type: ignore[attr-defined]
    version_stub.pinned_model = lambda alias: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.policy.version", version_stub)

    retrieval_pkg = types.ModuleType("citadel.retrieval")
    retrieval_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "retrieval")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval", retrieval_pkg)

    errors_stub = types.ModuleType("citadel.retrieval.errors")
    errors_stub.RetrievalUnavailable = RuntimeError  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.errors", errors_stub)

    spec = importlib.util.spec_from_file_location(
        mod_name,
        _SRC_ROOT / "citadel" / "model_routing.py",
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


mr = _load_model_routing()


class _FixedEmbedder:
    def embed(self, texts: object) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]  # type: ignore[attr-defined]


def _make_table() -> object:
    return mr.TierTable(
        version=1,
        safe="strong",
        threshold=0.5,
        margin=0.1,
        complexity=None,
        tiers=(
            mr.Tier(name="cheap", model="cheap-model", exemplars=("hi",)),
            mr.Tier(name="strong", model="strong-model", exemplars=("analyze",)),
        ),
        rules=(),
        digest="sha256:test",
    )


class ModelRoutingNonFiniteScoreTests(unittest.TestCase):
    def test_nan_similarity_falls_back_to_safe_tier(self) -> None:
        table = _make_table()
        choice = mr._by_embedding("hello", table, _FixedEmbedder())
        self.assertIsNotNone(choice)
        self.assertEqual(choice.stage, mr.COMPLEXITY)
        self.assertEqual(choice.tier, "", "NaN score/margin must escalate to safe tier")
        self.assertTrue(math.isfinite(choice.score))

    def test_nan_margin_falls_back_to_safe_tier(self) -> None:
        table = _make_table()
        original = mr._similarity
        mr._similarity = lambda text, tbl, emb: mr._Best(tier="cheap", score=0.9, margin=float("nan"))
        try:
            choice = mr._by_embedding("hello", table, _FixedEmbedder())
        finally:
            mr._similarity = original
        self.assertIsNotNone(choice)
        self.assertEqual(choice.stage, mr.COMPLEXITY)
        self.assertEqual(choice.tier, "", "NaN margin must escalate to safe tier")


if __name__ == "__main__":
    unittest.main()
