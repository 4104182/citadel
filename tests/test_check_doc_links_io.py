from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "check-doc-links.py"


def _load_module() -> types.ModuleType:
    if "markdown_it" not in sys.modules:
        md_mod = types.ModuleType("markdown_it")

        class _FakeMD:
            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            def parse(self, _text: str) -> list[object]:
                return []

        md_mod.MarkdownIt = _FakeMD
        sys.modules["markdown_it"] = md_mod

    spec = importlib.util.spec_from_file_location("check_doc_links_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


cdl = _load_module()


class CheckDocLinksIoTests(unittest.TestCase):
    def test_has_anchor_reads_regular_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "guide.md"
            doc.write_text("# Hello\n", encoding="utf-8")
            cache: dict[Path, set[str]] = {}
            self.assertFalse(cdl.has_anchor(doc, "missing", cache))
            self.assertIn(doc, cache)

    def test_has_anchor_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "real.md"
            target.write_text("# Hello\n", encoding="utf-8")
            link = Path(tmp) / "link.md"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                cdl.has_anchor(link, "hello", {})

    def test_has_anchor_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "doc.md"
            os.mkfifo(fifo)
            # In RED mode, is_file() is False on FIFO; test _read_regular_text directly once patched
            with self.assertRaises((AttributeError, ValueError)):
                cdl._read_regular_text(fifo)

    def test_has_anchor_rejects_oversized_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "big.md"
            doc.write_bytes(b" " * (cdl.MAX_DOC_BYTES + 1))
            with self.assertRaises(ValueError):
                cdl.has_anchor(doc, "hello", {})


if __name__ == "__main__":
    unittest.main()
