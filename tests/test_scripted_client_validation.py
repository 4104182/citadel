from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from citadel.accounting import Usage


def _load_mod(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, SRC / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_orig_modules = {
    name: sys.modules.get(name)
    for name in ("citadel.model", "citadel.model.types", "citadel.model.scripted")
}
_pkg = types.ModuleType("citadel.model")
_pkg.__path__ = [str(SRC / "citadel" / "model")]  # type: ignore[attr-defined]
sys.modules["citadel.model"] = _pkg
try:
    _types = _load_mod("citadel.model.types", "citadel/model/types.py")
    _scripted = _load_mod("citadel.model.scripted", "citadel/model/scripted.py")
    Reply = _types.Reply
    ScriptedClient = _scripted.ScriptedClient
finally:
    for name, orig in _orig_modules.items():
        if orig is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = orig


def _reply(text: str = "ok"):
    return Reply(
        content=text,
        tools=(),
        usage=Usage(prompt_tokens=1, completion_tokens=1, cost_usd=0.0, cost_source="reported"),
        model="test",
        latency_ms=1,
    )


class ScriptedClientValidationTests(unittest.TestCase):
    def test_valid_replies_returned_in_order(self) -> None:
        client = ScriptedClient([_reply("one"), _reply("two")])
        self.assertEqual(client.complete(messages=[]).content, "one")
        self.assertEqual(client.complete(messages=[]).content, "two")
        self.assertEqual(client.calls, 2)
        with self.assertRaises(AssertionError):
            client.complete(messages=[])

    def test_str_or_bytes_rejected(self) -> None:
        for bad in ("oops", b"oops"):
            with self.subTest(bad=bad), self.assertRaises(TypeError):
                ScriptedClient(bad)  # type: ignore[arg-type]

    def test_non_reply_item_rejected(self) -> None:
        with self.assertRaises(TypeError):
            ScriptedClient([_reply("ok"), "not-a-reply"])  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
