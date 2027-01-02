"""Regression tests for bounded HTTP reads in scripts/read-eval-samples.py."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "read-eval-samples.py"


def _load_module():
    fake_citadel = types.ModuleType("citadel")
    fake_db = types.ModuleType("citadel.db")
    fake_db.tenant_connection = lambda *_args, **_kwargs: None
    fake_env = types.ModuleType("citadel.env")
    fake_env.optional_secret = lambda *_args, **_kwargs: None
    fake_evals = types.ModuleType("citadel.evals")
    fake_online = types.ModuleType("citadel.evals.online")
    fake_online.replay = lambda *_args, **_kwargs: []
    fake_evals.online = fake_online

    with mock.patch.dict(
        sys.modules,
        {
            "citadel": fake_citadel,
            "citadel.db": fake_db,
            "citadel.env": fake_env,
            "citadel.evals": fake_evals,
            "citadel.evals.online": fake_online,
        },
    ):
        spec = importlib.util.spec_from_file_location("read_eval_samples_under_test", SCRIPT_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()
        return False


class ReadEvalSamplesHttpTest(unittest.TestCase):
    def setUp(self):
        self.mod = _load_module()

    def test_fetch_reads_valid_json_within_limit(self):
        body = json.dumps({"datasets": [{"dataset_id": "ds-1"}]}).encode()
        req = urllib.request.Request("http://mlflow:5000/api/3.0/mlflow/datasets/search")
        with mock.patch.object(urllib.request, "urlopen", return_value=_FakeResponse(body)):
            out = self.mod.fetch(req)
        self.assertEqual(out, {"datasets": [{"dataset_id": "ds-1"}]})

    def test_read_bounded_rejects_oversized_response(self):
        oversized = _FakeResponse(b"x" * 16)
        with self.assertRaisesRegex(ValueError, "maximum allowed size"):
            self.mod._read_bounded(oversized, limit=8)

    def test_fetch_rejects_oversized_payload(self):
        oversized = _FakeResponse(b" " * (self.mod.MAX_RESPONSE_BYTES + 1))
        req = urllib.request.Request("http://mlflow:5000/api/3.0/mlflow/datasets/search")
        with mock.patch.object(urllib.request, "urlopen", return_value=oversized):
            with self.assertRaisesRegex(ValueError, "maximum allowed size"):
                self.mod.fetch(req)
        self.assertTrue(oversized.closed)


if __name__ == "__main__":
    unittest.main()
