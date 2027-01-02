from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path


def _load_env():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "env.py"
    spec = importlib.util.spec_from_file_location("_citadel_env_ws_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestEnvSecretWhitespaceEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._key = "CITADEL_TEST_SECRET_WS_ENV"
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

    def test_whitespace_only_env_var_raises_key_error(self) -> None:
        mod = _load_env()
        os.environ.pop(self._file_key, None)
        for bad in ("", "   ", "\n\t "):
            with self.subTest(bad=bad):
                os.environ[self._key] = bad
                with self.assertRaises(KeyError):
                    mod.secret(self._key)

    def test_non_empty_env_var_is_returned(self) -> None:
        mod = _load_env()
        os.environ.pop(self._file_key, None)
        os.environ[self._key] = "tok-123"
        self.assertEqual(mod.secret(self._key), "tok-123")


if __name__ == "__main__":
    unittest.main()
