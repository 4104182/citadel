from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "routing.py"


def _load_routing():
    citadel_pkg = types.ModuleType("citadel")
    skills_mod = types.ModuleType("citadel.skills")
    skills_mod.pack_names = lambda: frozenset({"docs", "ops", "github"})
    prev = {k: sys.modules.get(k) for k in ("citadel", "citadel.skills")}
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.skills"] = skills_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.routing", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.routing"] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


routing = _load_routing()
PACKS = frozenset({"docs", "ops", "github"})


def _valid_table():
    return {
        "version": 1,
        "fallback": "docs",
        "rules": [
            {"id": "ops.logs", "agent": "ops", "kind": "action", "pattern": r"\blogs\b"},
        ],
    }


class RoutingInputValidationTests(unittest.TestCase):
    def test_parse_table_rejects_non_mapping(self) -> None:
        for bad in (None, [], "table", 123, True):
            with self.subTest(bad=bad):
                with self.assertRaises(routing.RoutingError):
                    routing.parse_table(bad, installed_packs=PACKS)  # type: ignore[arg-type]

    def test_parse_table_rejects_non_string_digest(self) -> None:
        with self.assertRaises(routing.RoutingError):
            routing.parse_table(_valid_table(), installed_packs=PACKS, digest=123)  # type: ignore[arg-type]

    def test_parse_table_rejects_whitespace_only_pattern(self) -> None:
        for pat in (" ", "   ", "\t\n"):
            raw = _valid_table()
            raw["rules"][0]["pattern"] = pat
            with self.subTest(pat=pat):
                with self.assertRaises(routing.RoutingError):
                    routing.parse_table(raw, installed_packs=PACKS)

    def test_parse_table_rejects_non_string_or_whitespace_agent_and_fallback(self) -> None:
        raw = _valid_table()
        raw["fallback"] = "   "
        with self.assertRaises(routing.RoutingError):
            routing.parse_table(raw, installed_packs=PACKS)

    def test_route_rejects_non_string_task(self) -> None:
        table = routing.parse_table(_valid_table(), installed_packs=PACKS)
        for bad in (None, b"check logs", 42, ["logs"]):
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError) as ctx:
                    routing.route(bad, table)  # type: ignore[arg-type]
                self.assertIn("task", str(ctx.exception))

    def test_valid_table_and_route_still_work(self) -> None:
        table = routing.parse_table(_valid_table(), installed_packs=PACKS, digest="sha256:abc")
        self.assertEqual(routing.route("check the logs", table).primary, "ops")
        self.assertEqual(routing.route("explain architecture", table).decision, routing.FALLBACK)


if __name__ == "__main__":
    unittest.main()
