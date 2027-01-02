from __future__ import annotations

import importlib.util
import io
import json
import pathlib
import sys
import types
import unittest
import urllib.error
from unittest import mock

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_model_client() -> types.ModuleType:
    """Load citadel.model.client directly without triggering unrelated package imports."""
    mod_name = "citadel_model_client_under_test"
    if mod_name in sys.modules:
        return sys.modules[mod_name]

    created_stubs: list[str] = []

    def _ensure_stub(name: str, module: types.ModuleType) -> None:
        if name not in sys.modules:
            sys.modules[name] = module
            created_stubs.append(name)

    citadel_pkg = types.ModuleType("citadel")
    citadel_pkg.__path__ = [str(_SRC_ROOT / "citadel")]  # type: ignore[attr-defined]
    _ensure_stub("citadel", citadel_pkg)

    dlp_stub = types.ModuleType("citadel.dlp")
    dlp_stub.gate = lambda *args, **kwargs: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.dlp", dlp_stub)

    model_pkg = types.ModuleType("citadel.model")
    model_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "model")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.model", model_pkg)

    types_spec = importlib.util.spec_from_file_location(
        "citadel.model.types",
        _SRC_ROOT / "citadel" / "model" / "types.py",
    )
    assert types_spec and types_spec.loader
    types_mod = importlib.util.module_from_spec(types_spec)
    _ensure_stub("citadel.model.types", types_mod)
    types_spec.loader.exec_module(types_mod)

    client_spec = importlib.util.spec_from_file_location(
        mod_name,
        _SRC_ROOT / "citadel" / "model" / "client.py",
    )
    assert client_spec and client_spec.loader
    client_mod = importlib.util.module_from_spec(client_spec)
    sys.modules[mod_name] = client_mod
    try:
        client_spec.loader.exec_module(client_mod)
    finally:
        for name in reversed(created_stubs):
            sys.modules.pop(name, None)

    return client_mod


model_client = _load_model_client()


class _TrackingResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.read_sizes: list[int | None] = []
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if size is None or size < 0:
            return self._payload
        return self._payload[:size]

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> _TrackingResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, url: str, code: int, msg: str) -> None:
        super().__init__(url, code, msg, hdrs=None, fp=io.BytesIO(b"error"))
        self.close_called = False

    def close(self) -> None:
        self.close_called = True
        super().close()


class ModelClientHttpHardeningTests(unittest.TestCase):
    def _make_client(self, opener: object) -> model_client.OmniRouteClient:  # type: ignore[name-defined]
        return model_client.OmniRouteClient(
            base_url="http://127.0.0.1:1/v1",
            api_key="test-key",
            analyzer_url="http://127.0.0.1:2",
            opener=opener,
        )

    def test_complete_closes_http_error_stream(self) -> None:
        err = _TrackingHTTPError("http://127.0.0.1:1/v1/chat/completions", 502, "Bad Gateway")

        def opener(_req: object, timeout: int = 0) -> object:
            raise err

        client = self._make_client(opener)
        with mock.patch.object(model_client.dlp, "gate"):
            with self.assertRaises(model_client.ModelUnavailable):
                client.complete(messages=[{"role": "user", "content": "hi"}])

        self.assertTrue(err.close_called, "HTTPError stream was not closed")

    def test_complete_rejects_oversized_response_with_bounded_read(self) -> None:
        limit = getattr(model_client, "MAX_RESPONSE_BYTES", 16 * 1024 * 1024)
        oversized = _TrackingResponse(b"x" * (limit + 10))

        def opener(_req: object, timeout: int = 0) -> _TrackingResponse:
            return oversized

        client = self._make_client(opener)
        with mock.patch.object(model_client.dlp, "gate"):
            with self.assertRaises(model_client.ModelUnavailable) as ctx:
                client.complete(messages=[{"role": "user", "content": "hi"}])

        self.assertEqual(oversized.read_sizes, [limit + 1])
        self.assertIn("exceeded", str(ctx.exception))
        self.assertTrue(oversized.closed)

    def test_complete_reads_valid_response_within_limit(self) -> None:
        limit = getattr(model_client, "MAX_RESPONSE_BYTES", 16 * 1024 * 1024)
        body = json.dumps(
            {
                "model": "test-model",
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            }
        ).encode()
        response = _TrackingResponse(body)

        def opener(_req: object, timeout: int = 0) -> _TrackingResponse:
            return response

        client = self._make_client(opener)
        with mock.patch.object(model_client.dlp, "gate"):
            reply = client.complete(messages=[{"role": "user", "content": "hi"}])

        self.assertEqual(reply.content, "ok")
        self.assertEqual(response.read_sizes, [limit + 1])
        self.assertTrue(response.closed)


if __name__ == "__main__":
    unittest.main()
