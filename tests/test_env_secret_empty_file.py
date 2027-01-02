from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


def _load_env():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "env.py"
    spec = importlib.util.spec_from_file_location("_citadel_env_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestEnvSecretEmptyFile(unittest.TestCase):
    def setUp(self) -> None:
        self._key = "CITADEL_TEST_SECRET_EMPTY_FILE"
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

    def test_empty_or_whitespace_secret_file_raises_key_error(self) -> None:
        mod = _load_env()
        os.environ.pop(self._key, None)
        for content in ("", "   \n\t "):
            with self.subTest(content=content):
                with tempfile.NamedTemporaryFile("w", encoding="ascii", delete=False) as fh:
                    fh.write(content)
                    tmp_path = fh.name
                try:
                    os.environ[self._file_key] = tmp_path
                    with self.assertRaises(KeyError):
                        mod.secret(self._key)
                finally:
                    Path(tmp_path).unlink(missing_ok=True)

    def test_non_empty_secret_file_returns_stripped_value(self) -> None:
        mod = _load_env()
        os.environ.pop(self._key, None)
        with tempfile.NamedTemporaryFile("w", encoding="ascii", delete=False) as fh:
            fh.write("  my-token\n")
            tmp_path = fh.name
        try:
            os.environ[self._file_key] = tmp_path
            self.assertEqual(mod.secret(self._key), "my-token")
        finally:
            Path(tmp_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
