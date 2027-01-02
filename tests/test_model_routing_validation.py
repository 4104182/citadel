from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "model_routing.py"


def _load_model_routing():
    citadel_pkg = types.ModuleType("citadel")
    dlp_mod = types.ModuleType("citadel.dlp")

    class DlpUnavailable(RuntimeError):
        pass

    @dataclass(frozen=True)
    class Verdict:
        text: str
        findings: tuple = ()

    dlp_mod.DlpUnavailable = DlpUnavailable
    dlp_mod.inspect = lambda text, **kwargs: Verdict(text=text, findings=())

    cache_mod = types.ModuleType("citadel.cache")
    cache_mod.cosine = lambda a, b: sum(x * y for x, y in zip(a, b))

    policy_pkg = types.ModuleType("citadel.policy")
    version_mod = types.ModuleType("citadel.policy.version")

    @dataclass(frozen=True)
    class PinnedModel:
        request: str
        reports: str

    version_mod.PinnedModel = PinnedModel
    version_mod.pinned_model = lambda alias: None

    retrieval_pkg = types.ModuleType("citadel.retrieval")
    errors_mod = types.ModuleType("citadel.retrieval.errors")

    class RetrievalUnavailable(RuntimeError):
        pass

    errors_mod.RetrievalUnavailable = RetrievalUnavailable

    names = (
        "citadel",
        "citadel.dlp",
        "citadel.cache",
        "citadel.policy",
        "citadel.policy.version",
        "citadel.retrieval",
        "citadel.retrieval.errors",
    )
    prev = {k: sys.modules.get(k) for k in names}
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.dlp"] = dlp_mod
    sys.modules["citadel.cache"] = cache_mod
    sys.modules["citadel.policy"] = policy_pkg
    sys.modules["citadel.policy.version"] = version_mod
    sys.modules["citadel.retrieval"] = retrieval_pkg
    sys.modules["citadel.retrieval.errors"] = errors_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.model_routing", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.model_routing"] = mod
        spec.loader.exec_module(mod)
        return mod, RetrievalUnavailable
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


mr, RetrievalUnavailable = _load_model_routing()


def _valid_table():
    return {
        "version": 1,
        "safe": "strong",
        "threshold": 0.5,
        "margin": 0.1,
        "complexity": {"chars": 500, "pattern": r"\barchitecture\b"},
        "tiers": [
            {"name": "fast", "model": "alias-fast", "exemplars": ["quick lookup"]},
            {"name": "strong", "model": "alias-strong", "exemplars": ["deep analysis"]},
        ],
        "rules": [
            {"id": "fast.ping", "tier": "fast", "pattern": r"\bping\b"},
        ],
    }


class _BadEmbedder:
    def __init__(self, payload) -> None:
        self.payload = payload

    def embed(self, texts):
        return self.payload


class ModelRoutingValidationTests(unittest.TestCase):
    def test_parse_table_rejects_non_mapping(self) -> None:
        for bad in (None, [], "table", 123):
            with self.subTest(bad=bad):
                with self.assertRaises(mr.TierError):
                    mr.parse_table(bad)  # type: ignore[arg-type]

    def test_parse_table_rejects_non_string_digest(self) -> None:
        with self.assertRaises(mr.TierError):
            mr.parse_table(_valid_table(), digest=123)  # type: ignore[arg-type]

    def test_parse_table_rejects_whitespace_only_patterns(self) -> None:
        raw = _valid_table()
        raw["rules"][0]["pattern"] = "   "
        with self.assertRaises(mr.TierError):
            mr.parse_table(raw)
        raw2 = _valid_table()
        raw2["complexity"]["pattern"] = "\t\n"
        with self.assertRaises(mr.TierError):
            mr.parse_table(raw2)

    def test_similarity_rejects_malformed_exemplar_vectors(self) -> None:
        table = mr.parse_table(_valid_table())
        for payload in (
            [[1.0, 0.0], None, [0.0, 1.0]],
            [[1.0, 0.0], [], [0.0, 1.0]],
            [[1.0, 0.0], ["bad", 0.0], [0.0, 1.0]],
        ):
            with self.subTest(payload=payload):
                decision = mr.choose_model(
                    "hello world",
                    table=table,
                    seams=mr.Seams(embedder=_BadEmbedder(payload)),
                )
                self.assertEqual(decision.stage, mr.UNAVAILABLE)
                self.assertEqual(decision.tier, "strong")

    def test_valid_table_and_rule_still_work(self) -> None:
        table = mr.parse_table(_valid_table(), digest="sha256:abc")
        decision = mr.choose_model("ping status", table=table)
        self.assertEqual(decision.stage, mr.INTENT)
        self.assertEqual(decision.tier, "fast")


if __name__ == "__main__":
    unittest.main()
