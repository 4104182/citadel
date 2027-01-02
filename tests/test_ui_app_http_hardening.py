import ast
import unittest
from pathlib import Path

APP_PATH = Path(__file__).resolve().parent.parent / "src" / "citadel" / "ui" / "app.py"


class _FakeStream:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self.requested: list[int | None] = []

    def read(self, n: int | None = None) -> bytes:
        self.requested.append(n)
        return self._data if n is None else self._data[:n]


def _load_read_bounded():
    source = APP_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(APP_PATH))
    nodes = [
        node for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name == "_read_bounded")
        or (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "MAX_HTTP_RESPONSE_BYTES" for t in node.targets)
        )
    ]
    ns = {"Any": object}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(APP_PATH), "exec"), ns)
    return ns["MAX_HTTP_RESPONSE_BYTES"], ns["_read_bounded"]


class UiAppHttpHardeningTests(unittest.TestCase):
    def test_read_bounded_enforces_limit(self):
        limit, read_bounded = _load_read_bounded()
        ok_stream = _FakeStream(b'{"ok":true}')
        self.assertEqual(read_bounded(ok_stream, 64), b'{"ok":true}')
        self.assertEqual(ok_stream.requested, [65])

        big_stream = _FakeStream(b"x" * 100)
        with self.assertRaises(ValueError):
            read_bounded(big_stream, 64)
        self.assertEqual(big_stream.requested, [65])
        self.assertEqual(limit, 16 * 1024 * 1024)

    def test_token_request_and_read_api_close_http_error_and_bound_reads(self):
        source = APP_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(APP_PATH))
        found = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in ("_token_request", "_read_api"):
                found[node.name] = node
        self.assertEqual(set(found), {"_token_request", "_read_api"})
        for name, fn in found.items():
            with self.subTest(func=name):
                seg = ast.get_source_segment(source, fn) or ""
                self.assertIn("_read_bounded(response)", seg)
                self.assertIn("exc.close()", seg)
                self.assertNotIn("response.read()", seg)


if __name__ == "__main__":
    unittest.main()
