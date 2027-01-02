from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def _load_modules() -> tuple[types.ModuleType, types.ModuleType]:
    """Load schema.py and rubric.py directly without triggering unrelated imports."""
    bounds_path = _ROOT / "src" / "citadel" / "tools" / "bounds.py"
    if "citadel.tools.bounds" not in sys.modules:
        spec = importlib.util.spec_from_file_location("citadel.tools.bounds", bounds_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.tools.bounds"] = mod
        spec.loader.exec_module(mod)

    if "citadel.evals.schema" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "citadel.evals.schema", _ROOT / "src" / "citadel" / "evals" / "schema.py"
        )
        assert spec and spec.loader
        schema_mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.evals.schema"] = schema_mod
        spec.loader.exec_module(schema_mod)
    else:
        schema_mod = sys.modules["citadel.evals.schema"]

    if "citadel.evals.graders" not in sys.modules:
        graders_stub = types.ModuleType("citadel.evals.graders")
        graders_stub.Grade = object
        sys.modules["citadel.evals.graders"] = graders_stub

    if "citadel.evals.rubric" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "citadel.evals.rubric", _ROOT / "src" / "citadel" / "evals" / "rubric.py"
        )
        assert spec and spec.loader
        rubric_mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.evals.rubric"] = rubric_mod
        spec.loader.exec_module(rubric_mod)
    else:
        rubric_mod = sys.modules["citadel.evals.rubric"]

    return schema_mod, rubric_mod


schema, rubric = _load_modules()


class EvalsBoundedFileReadsTests(unittest.TestCase):
    def test_load_cases_reads_valid_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            path.write_text(json.dumps({"cases": []}, allow_nan=False), encoding="utf-8")
            self.assertEqual(schema.load_cases(path), [])

    def test_load_cases_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target.json"
            target.write_text(json.dumps({"cases": []}, allow_nan=False), encoding="utf-8")
            link = Path(tmp) / "link.json"
            link.symlink_to(target)
            with self.assertRaises(schema.DatasetError):
                schema.load_cases(link)

    def test_load_cases_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "cases.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(schema.DatasetError):
                schema.load_cases(fifo)

    def test_load_cases_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.json"
            path.write_bytes(b" " * (schema.MAX_DATASET_BYTES + 1))
            with self.assertRaises(schema.DatasetError):
                schema.load_cases(path)

    def test_load_rubrics_reads_valid_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rubrics.json"
            payload = {
                "rubrics": [
                    {
                        "dimension": "faithfulness",
                        "version": 1,
                        "levels": {"1": "bad", "2": "good"},
                        "threshold": 2,
                    }
                ]
            }
            path.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
            loaded = rubric.load_rubrics(path)
            self.assertIn("faithfulness", loaded)

    def test_load_rubrics_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target.json"
            target.write_text(json.dumps({"rubrics": []}, allow_nan=False), encoding="utf-8")
            link = Path(tmp) / "link.json"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                rubric.load_rubrics(link)

    def test_load_rubrics_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "rubrics.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                rubric.load_rubrics(fifo)

    def test_load_rubrics_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.json"
            path.write_bytes(b" " * (schema.MAX_DATASET_BYTES + 1))
            with self.assertRaises(ValueError):
                rubric.load_rubrics(path)


if __name__ == "__main__":
    unittest.main()
