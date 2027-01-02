from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "judge-sample.py"


def _load_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("judge_sample_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


judge_sample = _load_module()


def _install_eval_stubs() -> dict[str, types.ModuleType]:
    rubric_mod = types.ModuleType("citadel.evals.rubric")
    rubric_mod.JudgeMisread = type("JudgeMisread", (Exception,), {})
    rubric_mod.JudgeUnavailable = type("JudgeUnavailable", (Exception,), {})
    rubric_mod.load_rubrics = lambda _path: {"plan": object()}
    rubric_mod.render_evidence = lambda _case: "evidence"

    schema_mod = types.ModuleType("citadel.evals.schema")
    case = types.SimpleNamespace(id="c-1", judge=("plan",))
    schema_mod.load_cases = lambda _path: [case]

    fake_judge = types.SimpleNamespace(
        score=lambda _r, _e: types.SimpleNamespace(score=3, rationale="ok")
    )
    return {"citadel.evals.rubric": rubric_mod, "citadel.evals.schema": schema_mod, "_judge": fake_judge}


class JudgeSampleIoTests(unittest.TestCase):
    def test_writes_scores_to_regular_output_file(self) -> None:
        stubs = _install_eval_stubs()
        fake_judge = stubs.pop("_judge")
        with tempfile.TemporaryDirectory() as tmp:
            rubrics = Path(tmp) / "rubrics.json"
            rubrics.write_text(json.dumps({"rubric_version": 1}, allow_nan=False), encoding="utf-8")
            out = Path(tmp) / "scores.json"
            with mock.patch.dict(sys.modules, stubs):
                with mock.patch.object(judge_sample, "RUBRICS", rubrics):
                    with mock.patch.object(judge_sample, "_judge", return_value=fake_judge):
                        rc = judge_sample.main(["--alias", "test-model", "--out", str(out)])
            self.assertEqual(rc, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["rubric_version"], 1)
            self.assertEqual(payload["items"][0]["score"], 3)

    def test_rejects_fifo_rubrics_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        stubs = _install_eval_stubs()
        fake_judge = stubs.pop("_judge")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "rubrics.fifo"
            os.mkfifo(fifo)
            out = Path(tmp) / "scores.json"
            with mock.patch.dict(sys.modules, stubs):
                with mock.patch.object(judge_sample, "RUBRICS", fifo):
                    with mock.patch.object(judge_sample, "_judge", return_value=fake_judge):
                        with self.assertRaises(ValueError):
                            judge_sample.main(["--alias", "test-model", "--out", str(out)])

    def test_rejects_symlink_rubrics(self) -> None:
        stubs = _install_eval_stubs()
        fake_judge = stubs.pop("_judge")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "real.json"
            target.write_text(json.dumps({"rubric_version": 1}, allow_nan=False), encoding="utf-8")
            link = Path(tmp) / "rubrics.json"
            link.symlink_to(target)
            out = Path(tmp) / "scores.json"
            with mock.patch.dict(sys.modules, stubs):
                with mock.patch.object(judge_sample, "RUBRICS", link):
                    with mock.patch.object(judge_sample, "_judge", return_value=fake_judge):
                        with self.assertRaises(OSError):
                            judge_sample.main(["--alias", "test-model", "--out", str(out)])

    def test_rejects_oversized_rubrics(self) -> None:
        stubs = _install_eval_stubs()
        fake_judge = stubs.pop("_judge")
        with tempfile.TemporaryDirectory() as tmp:
            rubrics = Path(tmp) / "big.json"
            rubrics.write_bytes(b" " * (judge_sample.MAX_RUBRIC_BYTES + 1))
            out = Path(tmp) / "scores.json"
            with mock.patch.dict(sys.modules, stubs):
                with mock.patch.object(judge_sample, "RUBRICS", rubrics):
                    with mock.patch.object(judge_sample, "_judge", return_value=fake_judge):
                        with self.assertRaises(ValueError):
                            judge_sample.main(["--alias", "test-model", "--out", str(out)])


if __name__ == "__main__":
    unittest.main()
