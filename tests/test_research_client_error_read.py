"""Regression test ensuring HTTPError body reads are bounded in research.client."""

from __future__ import annotations

import importlib.util
import io
import sys
import types
import unittest
import urllib.error
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "research" / "client.py"


def _load_client():
    net_stub = types.ModuleType("citadel.net")
    net_stub.open_url = lambda request, timeout=15, opener=None: opener(request, timeout=timeout)
    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules["citadel.net"] = net_stub

    spec = importlib.util.spec_from_file_location("citadel_research_client_err_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


client = _load_client()


class _RecordingStream(io.BytesIO):
    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.read_sizes: list[int | None] = []

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)


class TestResearchClientErrorBodyBounded(unittest.TestCase):
    def test_http_error_body_read_is_bounded(self) -> None:
        stream = _RecordingStream(b'{"detail": "refused"}')
        err = urllib.error.HTTPError(
            url="http://fetcher/fetch",
            code=400,
            msg="Bad Request",
            hdrs=None,  # type: ignore[arg-type]
            fp=stream,
        )

        def _raising_opener(*args, **kwargs):
            raise err

        with self.assertRaises(client.ResearchRefused):
            client._fetcher_payload("https://example.com/", "http://fetcher", _raising_opener)

        self.assertEqual(stream.read_sizes, [client.MAX_RESPONSE_BYTES])


if __name__ == "__main__":
    unittest.main()
