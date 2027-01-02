from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class _RunContext:
    run_id: str
    tenant_id: str
    user_id: str
    agent_id: str
    scopes: frozenset[str]
    risk_tier: str


class _Audit:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def append(self, **kwargs: object) -> None:
        self.events.append(dict(kwargs))


def _load_agents() -> tuple[types.ModuleType, types.ModuleType]:
    repo_root = Path(__file__).resolve().parents[1]
    src_root = repo_root / "src" / "citadel"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "citadel",
        "citadel.identity",
        "citadel.identity.run_token",
        "citadel.hashing",
        "citadel.tools",
        "citadel.tools.bounds",
        "_citadel_agents_val_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        pkg = types.ModuleType("citadel")
        pkg.__path__ = [str(src_root)]
        id_pkg = types.ModuleType("citadel.identity")
        rt_mod = types.ModuleType("citadel.identity.run_token")
        rt_mod.RunContext = _RunContext
        h_mod = types.ModuleType("citadel.hashing")
        h_mod.arguments_hash = lambda obj: "sha256:stub"
        tools_pkg = types.ModuleType("citadel.tools")
        tools_pkg.__path__ = [str(src_root / "tools")]

        sys.modules["citadel"] = pkg
        sys.modules["citadel.identity"] = id_pkg
        sys.modules["citadel.identity.run_token"] = rt_mod
        sys.modules["citadel.hashing"] = h_mod
        sys.modules["citadel.tools"] = tools_pkg

        spec_b = importlib.util.spec_from_file_location(
            "citadel.tools.bounds", src_root / "tools" / "bounds.py"
        )
        assert spec_b is not None and spec_b.loader is not None
        b_mod = importlib.util.module_from_spec(spec_b)
        sys.modules["citadel.tools.bounds"] = b_mod
        spec_b.loader.exec_module(b_mod)

        spec_a = importlib.util.spec_from_file_location(
            "_citadel_agents_val_test_mod", src_root / "agents.py"
        )
        assert spec_a is not None and spec_a.loader is not None
        a_mod = importlib.util.module_from_spec(spec_a)
        sys.modules["_citadel_agents_val_test_mod"] = a_mod
        spec_a.loader.exec_module(a_mod)
        return a_mod, b_mod
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestAgentsValidation(unittest.TestCase):
    def test_valid_result_is_accepted(self) -> None:
        agents, _ = _load_agents()
        ctx = _RunContext("r1", "t1", "u1", "a1", frozenset({"read"}), "T0")
        audit = _Audit()
        result = agents.AgentResult(
            answer=agents.answer("ok"),
            provenance=agents.Provenance(connector="local", agent="local", correlation_id="r1"),
            claims=agents.Claims(tenant_id="t1", scopes=frozenset({"read"}), tier="T0"),
        )
        self.assertIs(agents.accept(result, context=ctx, audit=audit), result)
        self.assertEqual(audit.events[0]["event_type"], agents.ACCEPTED)

    def test_non_string_provenance_field_is_refused_and_audited(self) -> None:
        agents, _ = _load_agents()
        ctx = _RunContext("r1", "t1", "u1", "a1", frozenset(), "T0")
        audit = _Audit()
        result = agents.AgentResult(
            answer=agents.answer("ok"),
            provenance=agents.Provenance(connector=None, agent="local", correlation_id="r1"),  # type: ignore[arg-type]
            claims=agents.Claims(tenant_id="t1"),
        )
        with self.assertRaises(agents.ConnectorRefused) as exc:
            agents.accept(result, context=ctx, audit=audit)
        self.assertEqual(exc.exception.rule_id, "agent.provenance_invalid")
        self.assertEqual(audit.events[0]["event_type"], agents.REFUSED)

    def test_non_string_answer_text_is_refused_and_audited(self) -> None:
        agents, bounds = _load_agents()
        ctx = _RunContext("r1", "t1", "u1", "a1", frozenset(), "T0")
        audit = _Audit()
        result = agents.AgentResult(
            answer=bounds.Bounded(text=123, sha256="x", original_bytes=0, kept_bytes=0),  # type: ignore[arg-type]
            provenance=agents.Provenance(connector="local", agent="local", correlation_id="r1"),
            claims=agents.Claims(tenant_id="t1"),
        )
        with self.assertRaises(agents.ConnectorRefused) as exc:
            agents.accept(result, context=ctx, audit=audit)
        self.assertEqual(exc.exception.rule_id, "agent.answer_untyped")
        self.assertEqual(audit.events[0]["event_type"], agents.REFUSED)

    def test_bare_string_scopes_is_refused(self) -> None:
        agents, _ = _load_agents()
        ctx = _RunContext("r1", "t1", "u1", "a1", frozenset({"r", "e", "a", "d"}), "T0")
        audit = _Audit()
        result = agents.AgentResult(
            answer=agents.answer("ok"),
            provenance=agents.Provenance(connector="local", agent="local", correlation_id="r1"),
            claims=agents.Claims(tenant_id="t1", scopes="read"),  # type: ignore[arg-type]
        )
        with self.assertRaises(agents.ConnectorRefused) as exc:
            agents.accept(result, context=ctx, audit=audit)
        self.assertEqual(exc.exception.rule_id, "agent.scope_widened")
        self.assertEqual(audit.events[0]["event_type"], agents.REFUSED)


if __name__ == "__main__":
    unittest.main()
