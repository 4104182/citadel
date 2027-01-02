from __future__ import annotations

import importlib
import sys
import types
import unittest


def _install_qdrant_stub() -> None:
    if "qdrant_client" in sys.modules:
        return
    try:
        import qdrant_client  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    pkg = types.ModuleType("qdrant_client")
    pkg.models = types.SimpleNamespace()  # type: ignore[attr-defined]
    sys.modules["qdrant_client"] = pkg


_install_qdrant_stub()
corpus = importlib.import_module("citadel.retrieval.corpus")


class _Point:
    def __init__(self, uri: str, rev: str) -> None:
        self.payload = {"source_uri": uri, "revision": rev}


class _CyclicClient:
    def __init__(self, max_calls: int = 5) -> None:
        self.calls = 0
        self.max_calls = max_calls

    def scroll(self, **_kwargs: object) -> tuple[list[_Point], object]:
        self.calls += 1
        if self.calls > self.max_calls:
            raise AssertionError("indexed_chunks entered an infinite scroll loop")
        return [_Point("fs:a.md", "r1")], "cursor-1"


class _NormalClient:
    def __init__(self) -> None:
        self.calls = 0

    def scroll(self, **_kwargs: object) -> tuple[list[_Point], object]:
        self.calls += 1
        if self.calls == 1:
            return [_Point("fs:a.md", "r1")], "cursor-2"
        return [_Point("fs:b.md", "r2")], None


class TestCorpusScrollCycle(unittest.TestCase):
    def test_repeated_offset_raises_runtime_error(self) -> None:
        with self.assertRaises(RuntimeError):
            corpus.indexed_chunks(_CyclicClient(), "citadel")

    def test_normal_pagination_collects_all_chunks(self) -> None:
        self.assertEqual(
            corpus.indexed_chunks(_NormalClient(), "citadel"),
            [("fs:a.md", "r1"), ("fs:b.md", "r2")],
        )


if __name__ == "__main__":
    unittest.main()
