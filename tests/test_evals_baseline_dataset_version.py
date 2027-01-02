"""Regression tests for dataset_version validation in evals.baseline."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import tempfile
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "evals" / "baseline.py"


class _DatasetError(ValueError):
    pass


_citadel_stub = types.ModuleType("citadel")
_evals_stub = types.ModuleType("citadel.evals")
_graders_stub = types.ModuleType("citadel.evals.graders")
_graders_stub.Grade = object
_schema_stub = types.ModuleType("citadel.evals.schema")
_schema_stub.Case = object
_schema_stub.DatasetError = _DatasetError
sys.modules.setdefault("citadel", _citadel_stub)
sys.modules.setdefault("citadel.evals", _evals_stub)
sys.modules["citadel.evals.graders"] = _graders_stub
sys.modules["citadel.evals.schema"] = _schema_stub

_SPEC = importlib.util.spec_from_file_location("citadel_evals_baseline_test_dv", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

dataset_version = _MOD.dataset_version
DatasetError = _MOD.DatasetError


class TestBaselineDatasetVersion(unittest.TestCase):
    def _write_dataset(self, tmpdir: str, payload: object) -> pathlib.Path:
        path = pathlib.Path(tmpdir) / "dataset.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_valid_positive_int_version_returns_v_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            self.assertEqual(dataset_version(self._write_dataset(tmpdir, {"dataset_version": 3})), "v3")

    def test_bool_true_version_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(DatasetError):
                dataset_version(self._write_dataset(tmpdir, {"dataset_version": True}))

    def test_bool_false_version_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(DatasetError):
                dataset_version(self._write_dataset(tmpdir, {"dataset_version": False}))

    def test_zero_or_negative_version_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(DatasetError):
                dataset_version(self._write_dataset(tmpdir, {"dataset_version": 0}))
            with self.assertRaises(DatasetError):
                dataset_version(self._write_dataset(tmpdir, {"dataset_version": -1}))


if __name__ == "__main__":
    unittest.main()
