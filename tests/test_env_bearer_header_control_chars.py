from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path


def _load_env():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "env.py"
    spec = importlib.util.spec_from_file_location("_citadel_env_bh_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestEnvBearerHeaderControlChars(unittest.TestCase):
    def setUp(self) -> None:
        self._key = "CITADEL_TEST_BEARER_TOKEN"
        self._file_key = f"{self._key}_FILE"
        self._old_key = os.environ.get(self._key)
        self._old_file_key = os.environ.get(self._file_key)

    def tearDown(self) -> None:
        if self._old_key is None:
            os.environ.pop(self._key, None)
        else:
            os.environ[self._key] = self._old_key
        if self._old_file_key is None:
            os.environ.pop(self._file_key, None)
        else:
            os.environ[self._file_key] = self._old_file_key

    def test_rejects_control_characters_in_bearer_token(self) -> None:
        mod = _load_env()
        for bad in ("tok\r\nX-Injected: 1", "tok\nnext", "tok\x00nul", "tok\ttab", "tok\x7f"):
            with self.subTest(bad=bad):
                mod.optional_secret = lambda name, v=bad: v
                with self.assertRaises(ValueError):
                    mod.bearer_header(self._key)

    def test_returns_header_for_clean_token_and_empty_when_unset(self) -> None:
        mod = _load_env()
        os.environ.pop(self._file_key, None)
        os.environ.pop(self._key, None)
        self.assertEqual(mod.bearer_header(self._key), {})
        os.environ[self._key] = "tok-clean-123"
        self.assertEqual(
            mod.bearer_header(self._key),
            {"Authorization": "Bearer tok-clean-123"},
        )


if __name__ == "__main__":
    unittest.main()
