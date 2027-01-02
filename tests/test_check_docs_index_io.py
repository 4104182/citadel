from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "check-docs-index.py"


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

    spec = importlib.util.spec_from_file_location("check_docs_index_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


cdi = _load_module()


class CheckDocsIndexIoTests(unittest.TestCase):
    def test_main_rejects_symlink_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "real.md"
            target.write_text("# Index\n", encoding="utf-8")
            link = Path(tmp) / "README.md"
            link.symlink_to(target)
            with mock.patch.object(cdi, "INDEX", link):
                with mock.patch.object(cdi, "docs_pages", return_value=[]):
                    with self.assertRaises(OSError):
                        cdi.main()

    def test_read_regular_text_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "README.md"
            os.mkfifo(fifo)
            with self.assertRaises((AttributeError, ValueError)):
                cdi._read_regular_text(fifo)

    def test_main_rejects_oversized_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "README.md"
            big.write_bytes(b" " * (cdi.MAX_DOC_BYTES + 1))
            with mock.patch.object(cdi, "INDEX", big):
                with mock.patch.object(cdi, "docs_pages", return_value=[]):
                    with self.assertRaises(ValueError):
                        cdi.main()

    def test_main_reads_regular_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            idx = Path(tmp) / "README.md"
            idx.write_text("# Index\n", encoding="utf-8")
            with mock.patch.object(cdi, "INDEX", idx):
                with mock.patch.object(cdi, "docs_pages", return_value=[]):
                    self.assertEqual(cdi.main(), 0)


if __name__ == "__main__":
    unittest.main()
