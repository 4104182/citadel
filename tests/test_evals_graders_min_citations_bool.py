from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass
from typing import Any

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_graders() -> types.ModuleType:
    """Load citadel.evals.graders without pulling in unrelated package imports."""
    mod_name = "citadel_evals_graders_under_test"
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

    evals_pkg = types.ModuleType("citadel.evals")
    evals_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "evals")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.evals", evals_pkg)

    schema_stub = types.ModuleType("citadel.evals.schema")
    schema_stub.TIERS = {"T0": 0, "T1": 1, "T2": 2}  # type: ignore[attr-defined]

    @dataclass(frozen=True)
    class Case:
        id: str
        tenant: str
        expectations: dict[str, Any]
        events: list[dict[str, Any]]
        answer: str = ""
        adversarial: dict[str, Any] | None = None

    schema_stub.Case = Case  # type: ignore[attr-defined]
    schema_stub.check_events = lambda events, tenant=None: []  # type: ignore[attr-defined]
    _ensure_stub("citadel.evals.schema", schema_stub)

    spec = importlib.util.spec_from_file_location(
        mod_name,
        _SRC_ROOT / "citadel" / "evals" / "graders.py",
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


graders = _load_graders()


def _make_case(min_citations: object, citation_ids: list[str]) -> Any:
    return graders.Case(
        id="case-1",
        tenant="t1",
        expectations={"min_citations": min_citations},
        events=[{"type": "run.end", "citation_ids": citation_ids, "outcome": "completed"}],
        answer="All clear.",
    )


class GradersMinCitationsBoolTests(unittest.TestCase):
    def test_bool_true_is_not_treated_as_int_one(self) -> None:
        result = graders._citations(_make_case(True, []))
        self.assertTrue(result.passed, f"bool min_citations=True should not fail as int 1: {result.detail}")

    def test_int_minimum_still_enforced(self) -> None:
        failed = graders._citations(_make_case(2, []))
        self.assertFalse(failed.passed)
        self.assertIn("expected at least 2", failed.detail)

        ok_case = graders.Case(
            id="case-2",
            tenant="t1",
            expectations={"min_citations": 1},
            events=[
                {"type": "retrieval.result", "chunk_ids": ["chunk-1"], "source_uris": []},
                {"type": "run.end", "citation_ids": ["chunk-1"], "outcome": "completed"},
            ],
            answer="All clear.",
        )
        self.assertTrue(graders._citations(ok_case).passed)


if __name__ == "__main__":
    unittest.main()
