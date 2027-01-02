from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


class _DatasetError(ValueError):
    pass


def _load_baseline() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "evals" / "baseline.py"
    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "citadel",
        "citadel.evals",
        "citadel.evals.graders",
        "citadel.evals.schema",
        "_citadel_evals_baseline_row_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)
    try:
        pkg_c = types.ModuleType("citadel")
        pkg_e = types.ModuleType("citadel.evals")
        mod_g = types.ModuleType("citadel.evals.graders")
        mod_g.Grade = object
        mod_s = types.ModuleType("citadel.evals.schema")
        mod_s.Case = object
        mod_s.DatasetError = _DatasetError
        sys.modules["citadel"] = pkg_c
        sys.modules["citadel.evals"] = pkg_e
        sys.modules["citadel.evals.graders"] = mod_g
        sys.modules["citadel.evals.schema"] = mod_s

        spec = importlib.util.spec_from_file_location("_citadel_evals_baseline_row_test_mod", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_evals_baseline_row_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestEvalsBaselineRowValidation(unittest.TestCase):
    def test_valid_row_passes(self) -> None:
        mod = _load_baseline()
        row = mod.row_from(
            {"dataset": "v1", "prompts": "docs", "model": "fast", "judge": "offline"},
            {"policy": {"passed": 3, "total": 4, "gating": True}},
            recorded="2027-01-02",
        )
        self.assertEqual(row.scores["policy"].passed, 3)
        self.assertEqual(row.scores["policy"].total, 4)

    def test_missing_key_field_raises_dataset_error(self) -> None:
        mod = _load_baseline()
        with self.assertRaises(_DatasetError):
            mod._row({"dataset": "v1", "prompts": "docs"}, Path("b.json"))

    def test_non_dict_scores_raises_dataset_error(self) -> None:
        mod = _load_baseline()
        with self.assertRaises(_DatasetError):
            mod._row(
                {"dataset": "v1", "prompts": "docs", "model": "fast", "scores": ["bad"]},
                Path("b.json"),
            )

    def test_invalid_score_counts_raise_dataset_error(self) -> None:
        mod = _load_baseline()
        for bad in (
            {"passed": True, "total": 1},
            {"passed": -1, "total": 2},
            {"passed": 5, "total": 3},
            {"passed": 1, "total": "2"},
            {"passed": 1},
        ):
            with self.subTest(bad=bad), self.assertRaises(_DatasetError):
                mod.row_from(
                    {"dataset": "v1", "prompts": "docs", "model": "fast"},
                    {"policy": bad},
                )


if __name__ == "__main__":
    unittest.main()
