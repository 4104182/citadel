from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_catalog() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "catalog.py"
    spec = importlib.util.spec_from_file_location("_citadel_policy_catalog_enum_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["_citadel_policy_catalog_enum_test_mod"] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.pop("_citadel_policy_catalog_enum_test_mod", None)


class TestPolicyCatalogEnums(unittest.TestCase):
    def test_rejects_invalid_param_kind(self) -> None:
        mod = _load_catalog()
        for bad in ("unknown", "FLAG", "", None, 1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                mod._param({"name": "x", "in": bad})

    def test_rejects_invalid_tier_transport_and_origin(self) -> None:
        mod = _load_catalog()
        for field, bad in (
            ("tier", "T3"),
            ("tier", "t2"),
            ("transport", "ssh"),
            ("content_origin", "External"),
        ):
            raw = {"tier": "T0", "agent": "docker", field: bad}
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                mod._tool_spec("t", raw)


if __name__ == "__main__":
    unittest.main()
