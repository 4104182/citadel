import importlib.util
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check-doc-links.py"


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
        spec = importlib.util.spec_from_file_location("check_doc_links_mod", SCRIPT)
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


class TestCheckDocLinksHardening(unittest.TestCase):
    def test_tracked_markdown_falls_back_on_timeout_and_oserror(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "README.md"
            doc.write_text("# Hi\n", encoding="utf-8")
            with mock.patch.object(mod, "ROOT", root):
                for exc in (subprocess.TimeoutExpired(["git"], 30), FileNotFoundError("git")):
                    with mock.patch.object(mod.subprocess, "run", side_effect=exc):
                        self.assertEqual(mod.tracked_markdown(), [doc])

    def test_check_link_skips_uppercase_schemes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "README.md"
            src.write_text("# Hi\n", encoding="utf-8")
            with mock.patch.object(mod, "ROOT", root):
                for href in (
                    "HTTPS://example.com/path",
                    "HTTP://example.com",
                    "Mailto:ops@example.com",
                    "TEL:+15551234",
                ):
                    self.assertIsNone(mod.check_link(src, href, {}))

    def test_check_link_reports_nul_byte_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "README.md"
            src.write_text("# Hi\n", encoding="utf-8")
            with mock.patch.object(mod, "ROOT", root):
                problem = mod.check_link(src, "bad%00path.md", {})
                self.assertIsNotNone(problem)
                self.assertIn("bad%00path.md", problem)

    def test_main_reports_unreadable_utf8_file_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "bad.md"
            bad.write_bytes(b"\xff\xfe\x00\x01")
            with mock.patch.object(mod, "ROOT", root):
                with mock.patch.object(sys, "argv", ["check-doc-links.py", str(bad)]):
                    rc = mod.main()
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
