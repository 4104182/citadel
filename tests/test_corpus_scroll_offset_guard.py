from __future__ import annotations

import importlib.util
import signal
import sys
import types
import unittest
from pathlib import Path


def _load_corpus() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "retrieval" / "corpus.py"
    saved = {
        "qdrant_client": sys.modules.get("qdrant_client"),
        "_citadel_corpus_test_mod": sys.modules.get("_citadel_corpus_test_mod"),
    }
    try:
        mod_qdrant = types.ModuleType("qdrant_client")
        mod_qdrant.models = types.SimpleNamespace()
        sys.modules["qdrant_client"] = mod_qdrant

        spec = importlib.util.spec_from_file_location("_citadel_corpus_test_mod", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_corpus_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _Point:
    def __init__(self, payload: dict[str, str]) -> None:
        self.payload = payload


class _RepeatingClient:
    def __init__(self, pages: list[tuple[list[_Point], object]]) -> None:
        self._pages = pages
        self._idx = 0

    def scroll(self, **kwargs: object) -> tuple[list[_Point], object]:
        page = self._pages[min(self._idx, len(self._pages) - 1)]
        self._idx += 1
        return page


def _on_alarm(signum: int, frame: object) -> None:
    raise TimeoutError("indexed_chunks scroll hung")


class TestCorpusScrollOffsetGuard(unittest.TestCase):
    def test_reads_multi_page_chunks_until_none(self) -> None:
        mod = _load_corpus()
        client = _RepeatingClient(
            [
                ([_Point({"source_uri": "fs:a.md", "revision": "r1"})], "tok-1"),
                ([_Point({"source_uri": "fs:b.md", "revision": "r2"})], None),
            ]
        )
        self.assertEqual(
            mod.indexed_chunks(client, "citadel_lab"),
            [("fs:a.md", "r1"), ("fs:b.md", "r2")],
        )

    def test_raises_on_repeated_scroll_offset(self) -> None:
        mod = _load_corpus()
        client = _RepeatingClient(
            [
                ([_Point({"source_uri": "fs:a.md", "revision": "r1"})], "tok-1"),
                ([_Point({"source_uri": "fs:b.md", "revision": "r2"})], "tok-1"),
            ]
        )
        old_handler = signal.signal(signal.SIGALRM, _on_alarm)
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.2)
            with self.assertRaises(RuntimeError) as ctx:
                mod.indexed_chunks(client, "citadel_lab")
            self.assertIn("repeated offset", str(ctx.exception))
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)

    def test_raises_on_cyclic_scroll_offset(self) -> None:
        mod = _load_corpus()
        cycle = [
            ([_Point({"source_uri": "fs:a.md", "revision": "r1"})], "tok-1"),
            ([_Point({"source_uri": "fs:b.md", "revision": "r2"})], "tok-2"),
            ([_Point({"source_uri": "fs:c.md", "revision": "r3"})], "tok-1"),
        ]
        client = _RepeatingClient(cycle)
        old_handler = signal.signal(signal.SIGALRM, _on_alarm)
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.2)
            with self.assertRaises(RuntimeError) as ctx:
                mod.indexed_chunks(client, "citadel_lab")
            self.assertIn("repeated offset", str(ctx.exception))
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)


if __name__ == "__main__":
    unittest.main()
