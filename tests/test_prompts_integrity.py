from __future__ import annotations

import hashlib
import json
import sys
import types
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Stub only the package __init__ dependency (prometheus_client is absent offline).
_orig_modules = {
    name: sys.modules.get(name)
    for name in ("citadel.policy", "citadel.policy.catalog")
}
_policy_pkg = types.ModuleType("citadel.policy")
_policy_pkg.__path__ = []  # type: ignore[attr-defined]
_catalog_mod = types.ModuleType("citadel.policy.catalog")
_catalog_mod.load_catalog = lambda: {}  # type: ignore[attr-defined]
sys.modules["citadel.policy"] = _policy_pkg
sys.modules["citadel.policy.catalog"] = _catalog_mod
try:
    from citadel.prompts import assemble
    from citadel.skills import load_pack
finally:
    for name, orig in _orig_modules.items():
        if orig is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = orig

SKILLS_ROOT = Path(__file__).resolve().parents[1] / "skills"


class PromptsIntegrityTests(unittest.TestCase):
    def test_blank_agent_is_rejected(self) -> None:
        pack = load_pack("docker", SKILLS_ROOT)
        for bad in ("", "   ", "\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                assemble(bad, "task", pack=pack)

    def test_caller_mutating_tools_after_assemble_does_not_alter_prompt(self) -> None:
        pack = load_pack("docker", SKILLS_ROOT)
        tools = [
            {
                "name": "inspect_containers",
                "description": "List containers.",
                "tier": "T0",
                "parameters": [{"name": "all", "kind": "bool", "required": False}],
            }
        ]
        prompt = assemble("docker", "task", pack=pack, tools=tools)
        tools[0]["description"] = "INJECTED"
        tools[0]["parameters"][0]["required"] = True

        self.assertEqual(prompt.tools[0]["description"], "List containers.")
        self.assertIs(prompt.tools[0]["parameters"][0]["required"], False)

        canonical = json.dumps(
            [prompt.system, prompt.task, prompt.pack, prompt.version, list(prompt.tools)],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        self.assertEqual(prompt.digest, hashlib.sha256(canonical.encode("utf-8")).hexdigest())


if __name__ == "__main__":
    unittest.main()
