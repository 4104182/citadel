import importlib.util
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check-docs-index.py"


def _load_module():
    injected = False
    saved = sys.modules.get("markdown_it")
    if saved is None:
        fake = types.ModuleType("markdown_it")

        class _FakeMarkdownIt:
            def __init__(self, *_args, **_kwargs):
                pass

            def parse(self, _text):
                return []

        fake.MarkdownIt = _FakeMarkdownIt
        sys.modules["markdown_it"] = fake
        injected = True
    try:
        spec = importlib.util.spec_from_file_location("check_docs_index_mod", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        if injected:
            sys.modules.pop("markdown_it", None)
        elif saved is not None:
            sys.modules["markdown_it"] = saved


mod = _load_module()


class TestCheckDocsIndexHardening(unittest.TestCase):
    def test_docs_pages_falls_back_on_timeout_and_oserror(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            page = docs / "guide.md"
            page.write_text("# Guide\n", encoding="utf-8")
            with mock.patch.object(mod, "ROOT", root):
                for exc in (subprocess.TimeoutExpired(["git"], 30), FileNotFoundError("git")):
                    with mock.patch.object(mod.subprocess, "run", side_effect=exc):
                        self.assertEqual(mod.docs_pages(), [page])

    def test_resolve_skips_uppercase_schemes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            src = docs / "README.md"
            src.write_text("# Index\n", encoding="utf-8")
            with mock.patch.object(mod, "ROOT", root):
                for href in (
                    "HTTPS://example.com/path",
                    "HTTP://example.com",
                    "Mailto:ops@example.com",
                    "TEL:+15551234",
                ):
                    self.assertIsNone(mod.resolve(src, href))

    def test_resolve_returns_none_on_nul_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            src = docs / "README.md"
            src.write_text("# Index\n", encoding="utf-8")
            with mock.patch.object(mod, "ROOT", root):
                self.assertIsNone(mod.resolve(src, "bad%00path.md"))

    def test_main_returns_1_on_unreadable_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            index = docs / "README.md"
            index.write_bytes(b"\xff\xfe\x00\x01")
            with mock.patch.object(mod, "ROOT", root), mock.patch.object(mod, "INDEX", index):
                self.assertEqual(mod.main(), 1)


if __name__ == "__main__":
    unittest.main()
