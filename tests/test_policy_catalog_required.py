from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


def _load_catalog():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "catalog.py"
    name = "_citadel_policy_catalog_req_test_mod"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    old = sys.modules.get(name)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        if old is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = old


class TestPolicyCatalogRequired(unittest.TestCase):
    def test_param_rejects_non_bool_required(self) -> None:
        mod = _load_catalog()
        for bad in ("false", "true", 1, 0, None, []):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    mod._param({"name": "target", "required": bad})

    def test_param_accepts_bool_required_and_default(self) -> None:
        mod = _load_catalog()
        self.assertIs(mod._param({"name": "target"}).required, False)
        self.assertIs(mod._param({"name": "target", "required": False}).required, False)
        self.assertIs(mod._param({"name": "target", "required": True}).required, True)


if __name__ == "__main__":
    unittest.main()
