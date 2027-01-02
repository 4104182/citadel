from __future__ import annotations

import importlib
import sys
import types
import unittest


def _install_stubs() -> None:
    if "citadel.metrics" not in sys.modules:
        try:
            import prometheus_client  # noqa: F401
        except ModuleNotFoundError:
            metrics = types.ModuleType("citadel.metrics")
            metrics.policy_denial = lambda *_a, **_kw: None  # type: ignore[attr-defined]
            sys.modules["citadel.metrics"] = metrics

    if "citadel.identity.run_token" not in sys.modules:
        try:
            import citadel.identity.run_token  # noqa: F401
        except ModuleNotFoundError:
            pkg = sys.modules.setdefault("citadel.identity", types.ModuleType("citadel.identity"))
            mod = types.ModuleType("citadel.identity.run_token")

            class _RunContext:
                def __init__(
                    self,
                    run_id: str,
                    tenant_id: str,
                    user_id: str,
                    agent_id: str,
                    scopes: frozenset[str],
                    risk_tier: str,
                ) -> None:
                    self.run_id = run_id
                    self.tenant_id = tenant_id
                    self.user_id = user_id
                    self.agent_id = agent_id
                    self.scopes = scopes
                    self.risk_tier = risk_tier

            mod.RunContext = _RunContext  # type: ignore[attr-defined]
            pkg.run_token = mod  # type: ignore[attr-defined]
            sys.modules["citadel.identity.run_token"] = mod


_install_stubs()
agents = importlib.import_module("citadel.agents")
run_token = importlib.import_module("citadel.identity.run_token")


class _FakeAudit:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, object]]] = []

    def append(self, **kwargs: object) -> None:
        self.events.append((str(kwargs["event_type"]), dict(kwargs["payload"])))  # type: ignore[arg-type]


class TestAgentsProvenanceValidation(unittest.TestCase):
    def _context(self) -> object:
        return run_token.RunContext(
            run_id="r1",
            tenant_id="t1",
            user_id="u1",
            agent_id="a1",
            scopes=frozenset(),
            risk_tier="T0",
        )

    def test_accept_refuses_non_string_provenance_fields(self) -> None:
        for bad in (
            agents.Provenance(connector=None, agent="a", correlation_id="c"),  # type: ignore[arg-type]
            agents.Provenance(connector="c", agent=123, correlation_id="id"),  # type: ignore[arg-type]
            agents.Provenance(connector="c", agent="a", correlation_id=["id"]),  # type: ignore[arg-type]
        ):
            audit = _FakeAudit()
            result = agents.AgentResult(
                answer=agents.answer("ok"),
                provenance=bad,
                claims=agents.Claims(tenant_id="t1"),
            )
            with self.assertRaises(agents.ConnectorRefused) as ctx:
                agents.accept(result, context=self._context(), audit=audit)  # type: ignore[arg-type]
            self.assertEqual(ctx.exception.rule_id, "agent.provenance_invalid")
            self.assertEqual(audit.events[0][0], agents.REFUSED)


if __name__ == "__main__":
    unittest.main()
