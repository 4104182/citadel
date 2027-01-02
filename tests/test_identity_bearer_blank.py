"""Regression tests for blank Bearer tokens in citadel.identity.bearer.require_run_token."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


def _ensure_stub(name: str, attrs: dict[str, object] | None = None) -> None:
    if name in sys.modules:
        return
    try:
        if importlib.util.find_spec(name) is not None:
            return
    except (ImportError, ValueError):
        pass
    mod = types.ModuleType(name)
    for key, val in (attrs or {}).items():
        setattr(mod, key, val)
    sys.modules[name] = mod


def _load_bearer():
    class _HTTPException(Exception):
        def __init__(self, status_code=500, detail=None):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    _ensure_stub(
        "fastapi",
        {
            "Header": lambda *a, **kw: None,
            "HTTPException": _HTTPException,
            "status": types.SimpleNamespace(
                HTTP_401_UNAUTHORIZED=401,
                HTTP_403_FORBIDDEN=403,
                HTTP_503_SERVICE_UNAVAILABLE=503,
            ),
        },
    )
    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "identity" / "bearer.py"
    spec = importlib.util.spec_from_file_location("citadel_identity_bearer_blank_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestIdentityBearerBlankToken(unittest.TestCase):
    def test_blank_bearer_header_returns_401_without_loading_key(self) -> None:
        bearer = _load_bearer()
        for header in (None, "", "Bearer ", "Bearer    ", "Bearer \t\n"):
            with self.subTest(header=header):
                with (
                    mock.patch.object(bearer, "_verification_key") as mock_key,
                    mock.patch.object(bearer, "verify_run_token") as mock_verify,
                ):
                    with self.assertRaises(bearer.HTTPException) as ctx:
                        bearer.require_run_token(audience="runner", authorization=header)
                self.assertEqual(ctx.exception.status_code, 401)
                self.assertEqual(ctx.exception.detail, "run token required")
                mock_key.assert_not_called()
                mock_verify.assert_not_called()

    def test_non_empty_bearer_token_is_stripped_and_verified(self) -> None:
        bearer = _load_bearer()
        sentinel = object()
        with (
            mock.patch.object(bearer, "_verification_key", return_value="pub") as mock_key,
            mock.patch.object(bearer, "verify_run_token", return_value=sentinel) as mock_verify,
        ):
            result = bearer.require_run_token(audience="runner", authorization="Bearer  tok123  ")
        self.assertIs(result, sentinel)
        mock_key.assert_called_once_with()
        mock_verify.assert_called_once_with("tok123", "pub", audience="runner")


if __name__ == "__main__":
    unittest.main()
