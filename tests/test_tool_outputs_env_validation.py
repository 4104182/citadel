import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "citadel" / "tool_outputs.py"


def _reload_with_env(env: dict[str, str]):
    with mock.patch.dict(os.environ, env, clear=False):
        spec = importlib.util.spec_from_file_location("tool_outputs_env_test", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod


class TestToolOutputsEnvValidation(unittest.TestCase):
    def test_invalid_or_non_positive_max_stored_bytes_falls_back(self):
        for bad in ("", "not-a-number", "0", "-10"):
            with self.subTest(value=bad):
                mod = _reload_with_env({"CITADEL_OUTPUT_STORE_MAX_BYTES": bad})
                self.assertEqual(mod.MAX_STORED_BYTES, 1_048_576)

    def test_invalid_or_non_positive_ttl_days_falls_back(self):
        for bad in ("", "not-a-number", "0", "-5"):
            with self.subTest(value=bad):
                mod = _reload_with_env({"CITADEL_OUTPUT_STORE_TTL_DAYS": bad})
                self.assertEqual(mod.TTL_DAYS, 90)

    def test_valid_positive_overrides_are_respected(self):
        mod = _reload_with_env(
            {"CITADEL_OUTPUT_STORE_MAX_BYTES": "2048", "CITADEL_OUTPUT_STORE_TTL_DAYS": "30"}
        )
        self.assertEqual(mod.MAX_STORED_BYTES, 2048)
        self.assertEqual(mod.TTL_DAYS, 30)


if __name__ == "__main__":
    unittest.main()
