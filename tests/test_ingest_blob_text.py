from __future__ import annotations

import base64
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Stub citadel.retrieval.__init__ dependencies (qdrant_client is absent offline).
_orig = {
    name: sys.modules.get(name)
    for name in (
        "citadel.retrieval",
        "citadel.retrieval.ingest",
        "citadel.policy",
        "citadel.policy.documents",
        "qdrant_client",
        "citadel.metrics",
    )
}
_ret_pkg = types.ModuleType("citadel.retrieval")
_ret_pkg.__path__ = [str(SRC / "citadel" / "retrieval")]  # type: ignore[attr-defined]
_pol_pkg = types.ModuleType("citadel.policy")
_pol_pkg.__path__ = [str(SRC / "citadel" / "policy")]  # type: ignore[attr-defined]
_doc_mod = types.ModuleType("citadel.policy.documents")
_doc_mod.object_id = lambda uri: f"document:{uri}"  # type: ignore[attr-defined]
sys.modules["citadel.retrieval"] = _ret_pkg
sys.modules["citadel.policy"] = _pol_pkg
_qdrant_mod = types.ModuleType("qdrant_client")
_qdrant_mod.QdrantClient = object  # type: ignore[attr-defined]
_qdrant_mod.models = types.SimpleNamespace()  # type: ignore[attr-defined]
sys.modules["citadel.policy.documents"] = _doc_mod
_metrics_mod = types.ModuleType("citadel.metrics")
sys.modules["qdrant_client"] = _qdrant_mod
sys.modules["citadel.metrics"] = _metrics_mod

try:
    spec = importlib.util.spec_from_file_location(
        "citadel.retrieval.ingest", SRC / "citadel" / "retrieval" / "ingest.py"
    )
    assert spec and spec.loader
    ingest = importlib.util.module_from_spec(spec)
    sys.modules["citadel.retrieval.ingest"] = ingest
    spec.loader.exec_module(ingest)
finally:
    for name, mod in _orig.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod


class _FakeResp:
    def __init__(self, payload: dict[str, object]) -> None:
        self._data = json.dumps(payload, allow_nan=False).encode("utf-8")

    def read(self, _n: int = -1) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None


def _opener(content: str):
    return lambda _req, timeout=None: _FakeResp({"encoding": "base64", "content": content})


class IngestBlobTextTests(unittest.TestCase):
    def test_valid_multiline_base64_decodes(self) -> None:
        raw = ("hello world\n" * 10).encode("utf-8")
        encoded = base64.encodebytes(raw).decode("ascii")
        out = ingest._blob_text(
            "org/repo",
            {"type": "blob", "sha": "abc", "path": "README.md", "size": len(raw)},
            {},
            _opener(encoded),
        )
        self.assertEqual(out, raw.decode("utf-8"))

    def test_corrupt_base64_returns_none(self) -> None:
        out = ingest._blob_text(
            "org/repo",
            {"type": "blob", "sha": "abc", "path": "bad.md", "size": 5},
            {},
            _opener("aGVs!@#bG8="),
        )
        self.assertIsNone(out)

    def test_decoded_oversized_blob_returns_none_even_when_tree_size_lies(self) -> None:
        big = b"a" * (ingest.MAX_FILE_BYTES + 1)
        encoded = base64.b64encode(big).decode("ascii")
        out = ingest._blob_text(
            "org/repo",
            {"type": "blob", "sha": "abc", "path": "big.md", "size": 1},
            {},
            _opener(encoded),
        )
        self.assertIsNone(out)


if __name__ == "__main__":
    unittest.main()
