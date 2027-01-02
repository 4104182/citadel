"""Regression tests for response, identifier, and ledger-row validation in citadel.evals.online."""

from __future__ import annotations

import importlib.util
import io
import json
import pathlib
import sys
import types
import unittest
import urllib.error

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"


def _load_online() -> types.ModuleType:
    saved = {
        name: sys.modules.get(name)
        for name in (
            "citadel",
            "citadel.evals",
            "citadel.evals.baseline",
            "citadel.evals.graders",
            "citadel.evals.schema",
        )
    }
    try:
        pkg = types.ModuleType("citadel")
        pkg.__path__ = [str(_SRC / "citadel")]
        sys.modules["citadel"] = pkg

        evals_pkg = types.ModuleType("citadel.evals")
        evals_pkg.__path__ = [str(_SRC / "citadel" / "evals")]
        sys.modules["citadel.evals"] = evals_pkg

        baseline_stub = types.ModuleType("citadel.evals.baseline")
        baseline_stub.Row = object
        sys.modules["citadel.evals.baseline"] = baseline_stub

        graders_stub = types.ModuleType("citadel.evals.graders")
        graders_stub.Grade = object
        graders_stub.grade = lambda case: []
        sys.modules["citadel.evals.graders"] = graders_stub

        schema_stub = types.ModuleType("citadel.evals.schema")
        schema_stub.Case = object
        schema_stub.check_events = lambda events, tenant: []
        sys.modules["citadel.evals.schema"] = schema_stub

        spec = importlib.util.spec_from_file_location(
            "citadel_evals_online_under_test",
            _SRC / "citadel" / "evals" / "online.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


online = _load_online()


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int) -> None:
        super().__init__(
            url="http://mlflow.local/api/3.0/mlflow/datasets/create",
            code=code,
            msg="err",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b"{}"),
        )
        self.closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


class EvalsOnlineValidationTests(unittest.TestCase):
    def test_create_dataset_rejects_malformed_payload(self) -> None:
        endpoint = online.Endpoint(tracking_uri="http://mlflow.local", experiment_id="1")
        for body in (
            b"{}",
            b'{"dataset": null}',
            b'{"dataset": {}}',
            b'{"dataset": {"dataset_id": ""}}',
            b'{"dataset": {"dataset_id": 123}}',
        ):
            with self.subTest(body=body):
                with self.assertRaises(online.DatasetError):
                    online.create_dataset(
                        endpoint=endpoint,
                        opener=lambda req, timeout=10, b=body: _FakeResponse(b),
                    )

    def test_merge_records_rejects_empty_or_unsafe_dataset_id(self) -> None:
        for bad_id in ("", "   ", "d-1/../admin", "d-1/extra", "d-1?x=1", "d-1#frag", "d-1\n"):
            endpoint = online.Endpoint(
                tracking_uri="http://mlflow.local",
                experiment_id="1",
                dataset_id=bad_id,
            )
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(online.DatasetError):
                    online.merge_records(
                        {"inputs": {}},
                        endpoint=endpoint,
                        opener=lambda req, timeout=10: _FakeResponse(b'{"inserted_count": 1}'),
                    )

    def test_call_closes_http_error_and_rejects_non_object_json(self) -> None:
        endpoint = online.Endpoint(tracking_uri="http://mlflow.local", experiment_id="1")
        err = _TrackingHTTPError(503)

        def fail_http(req: object, timeout: int = 10) -> None:
            raise err

        with self.assertRaises(online.DatasetError):
            online.create_dataset(endpoint=endpoint, opener=fail_http)
        self.assertTrue(err.closed)

        for body in (b"[]", b'"ok"', b"null", b'[["dataset", {}]]'):
            with self.subTest(body=body):
                with self.assertRaises(online.DatasetError):
                    online.create_dataset(
                        endpoint=endpoint,
                        opener=lambda req, timeout=10, b=body: _FakeResponse(b),
                    )

    def test_dataset_id_from_skips_malformed_rows(self) -> None:
        rows = [
            (1, "not-json"),
            (2, "[1, 2, 3]"),
            (3, "null"),
            (4, json.dumps({"dataset_id": ""})),
            (5, json.dumps({"dataset_id": "d-valid"})),
        ]
        self.assertEqual(online.dataset_id_from(rows), "d-valid")


if __name__ == "__main__":
    unittest.main()
