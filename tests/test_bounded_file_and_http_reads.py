"""Regression tests for bounded file/HTTP reads and non-blocking regular-file checks."""

from __future__ import annotations

import importlib.util
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from citadel import env  # noqa: E402


def _load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_ingest():
    if "qdrant_client" not in sys.modules:
        fake_qdrant = types.ModuleType("qdrant_client")
        fake_qdrant.QdrantClient = object
        fake_qdrant.models = types.SimpleNamespace(
            SparseVector=object,
            VectorParams=object,
            Distance=types.SimpleNamespace(COSINE="cosine"),
            SparseVectorParams=object,
            Modifier=types.SimpleNamespace(IDF="idf"),
            PointStruct=object,
        )
        sys.modules["qdrant_client"] = fake_qdrant
    if "prometheus_client" not in sys.modules:
        fake_prom = types.ModuleType("prometheus_client")
        fake_prom.Counter = lambda *a, **kw: None
        fake_prom.Histogram = lambda *a, **kw: None
        fake_prom.generate_latest = lambda *a, **kw: b""
        fake_prom.__path__ = []
        fake_prom.CONTENT_TYPE_LATEST = "text/plain"
        fake_prom.Gauge = lambda *a, **kw: None
        fake_prom_core = types.ModuleType("prometheus_client.core")
        fake_prom_core.CollectorRegistry = lambda *a, **kw: None
        sys.modules["prometheus_client"] = fake_prom
        fake_prom_expo = types.ModuleType("prometheus_client.exposition")
        fake_prom_expo.CONTENT_TYPE_LATEST = "text/plain"
        sys.modules["prometheus_client.core"] = fake_prom_core
        sys.modules["prometheus_client.exposition"] = fake_prom_expo
    return _load_module("citadel_retrieval_ingest_test", ROOT / "src/citadel/retrieval/ingest.py")


class EnvSecretFileTests(unittest.TestCase):
    def test_reads_valid_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "secret"
            p.write_text("top-secret\n", encoding="ascii")
            with mock.patch.dict(os.environ, {"TEST_BOUNDED_FILE": str(p)}, clear=False):
                self.assertEqual(env.secret("TEST_BOUNDED"), "top-secret")

    def test_rejects_oversized_secret_file(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "big"
            p.write_bytes(b"a" * (env.MAX_SECRET_BYTES + 1))
            with mock.patch.dict(os.environ, {"TEST_BOUNDED_FILE": str(p)}, clear=False):
                with self.assertRaises(ValueError):
                    env.secret("TEST_BOUNDED")

    def test_rejects_symlink_and_fifo_nonblocking(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            target = pathlib.Path(d) / "real"
            target.write_text("secret", encoding="ascii")
            link = pathlib.Path(d) / "link"
            link.symlink_to(target)
            with mock.patch.dict(os.environ, {"TEST_BOUNDED_FILE": str(link)}, clear=False):
                with self.assertRaises(OSError):
                    env.secret("TEST_BOUNDED")

            fifo = pathlib.Path(d) / "pipe"
            os.mkfifo(fifo)
            with mock.patch.dict(os.environ, {"TEST_BOUNDED_FILE": str(fifo)}, clear=False):
                with self.assertRaises(ValueError):
                    env.secret("TEST_BOUNDED")


class IngestBoundedReadsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ingest = _load_ingest()

    def test_rejects_fifo_and_oversized_files(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            base = pathlib.Path(d)
            ok_file = base / "ok.md"
            ok_file.write_text("hello", encoding="utf-8")
            big_file = base / "big.md"
            big_file.write_bytes(b"x" * (self.ingest.MAX_FILE_BYTES + 1))
            fifo = base / "fifo.md"
            os.mkfifo(fifo)

            docs = list(self.ingest.filesystem(base))
            self.assertEqual([doc.source_uri for doc in docs], ["fs:ok.md"])

    def test_github_json_bounds_response_size(self) -> None:
        class _FakeResponse:
            def __init__(self, payload: bytes) -> None:
                self.payload = payload
                self.requested_limit: int | None = None

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, n: int = -1) -> bytes:
                self.requested_limit = n
                return self.payload if n < 0 else self.payload[:n]

        fake = _FakeResponse(b"{" + b"a" * (self.ingest.MAX_GITHUB_RESPONSE_BYTES + 5))
        req = self.ingest.Request("https://api.github.com/repos/a/b/git/trees/HEAD")
        with mock.patch.object(self.ingest.net, "open_url", return_value=fake):
            with self.assertRaises(self.ingest.IngestRefused):
                self.ingest._github_json(req, None)
        self.assertEqual(fake.requested_limit, self.ingest.MAX_GITHUB_RESPONSE_BYTES + 1)


class PolicyDriftAlertBoundedReadTests(unittest.TestCase):
    def test_push_reads_bounded_and_closes_response(self) -> None:
        mod = _load_module("policy_drift_alert_test", ROOT / "scripts/policy-drift-alert.py")

        class _FakeResponse:
            status = 200

            def __init__(self) -> None:
                self.closed = False
                self.read_limit: int | None = None

            def read(self, n: int = -1) -> bytes:
                self.read_limit = n
                return b""

            def close(self) -> None:
                self.closed = True

        resp = _FakeResponse()

        class _FakeConn:
            def __init__(self, *args, **kwargs) -> None:
                self.closed = False

            def request(self, *args, **kwargs) -> None:
                pass

            def getresponse(self) -> _FakeResponse:
                return resp

            def close(self) -> None:
                self.closed = True

        with mock.patch.object(mod.http.client, "HTTPConnection", _FakeConn):
            mod.push(0, "http://127.0.0.1:19091")

        self.assertEqual(resp.read_limit, mod.MAX_RESPONSE_BYTES)
        self.assertTrue(resp.closed)


if __name__ == "__main__":
    unittest.main()
