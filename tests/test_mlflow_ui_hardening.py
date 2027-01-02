import io
import os
import re
import subprocess
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "mlflow-ui.sh"


def _extract_python_block() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    match = re.search(r"python3 - \"\$\{PORT\}\" <<'PY' \|\| true\n(.*?)\nPY\n", text, re.S)
    assert match is not None, "embedded python block not found"
    return match.group(1)


class _FakeResponse(io.BytesIO):
    def __init__(self, body: bytes):
        super().__init__(body)
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestMlflowUiHardening(unittest.TestCase):
    def test_status_rejects_invalid_port(self):
        for bad in ("not-a-port", "0", "70000"):
            env = {**os.environ, "PORT": bad}
            proc = subprocess.run(
                ["bash", str(SCRIPT), "--status"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertNotEqual(proc.returncode, 0, msg=f"PORT={bad}")
            self.assertIn("PORT", proc.stderr, msg=f"PORT={bad}")

    def test_embedded_python_handles_non_dict_and_malformed_experiments(self):
        code = _extract_python_block()
        for body in (b"[]", b'{"experiments": "bad"}', b'{"experiments": [{"other": 1}]}'):
            resp = _FakeResponse(body)
            with mock.patch("sys.argv", ["-", "5000"]):
                with mock.patch("urllib.request.urlopen", return_value=resp):
                    try:
                        exec(compile(code, "mlflow-ui.sh", "exec"), {})
                    except SystemExit as exc:
                        self.assertEqual(exc.code, 1)
                    self.assertTrue(
                        resp.read_sizes and resp.read_sizes[0] > 0,
                        msg=f"expected bounded read for {body!r}, got {resp.read_sizes!r}",
                    )

    def test_embedded_python_rejects_oversized_response(self):
        code = _extract_python_block()
        oversized = b'{"experiments": [{"name": "' + (b"x" * (1024 * 1024 + 32)) + b'"}]}'
        resp = _FakeResponse(oversized)
        with mock.patch("sys.argv", ["-", "5000"]):
            with mock.patch("urllib.request.urlopen", return_value=resp):
                with self.assertRaises(SystemExit) as ctx:
                    exec(compile(code, "mlflow-ui.sh", "exec"), {})
                self.assertEqual(ctx.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
