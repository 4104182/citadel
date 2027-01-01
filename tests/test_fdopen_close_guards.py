import ast
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _unguarded_fdopen_calls(root: pathlib.Path) -> list[str]:
    violations: list[str] = []
    for path in sorted((root / "src").rglob("*.py")):
        src = path.read_text(encoding="utf-8")
        lines = src.splitlines()
        tree = ast.parse(src, filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "fdopen"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in ("os", "_os")
            ):
                ctx = "\n".join(lines[max(0, node.lineno - 1) : min(len(lines), node.lineno + 8)])
                if "close(" not in ctx:
                    rel = path.relative_to(root).as_posix()
                    violations.append(f"{rel}:{node.lineno}")
    return violations


class TestFdopenCloseGuards(unittest.TestCase):
    def test_src_fdopen_calls_have_close_guards(self):
        self.assertEqual(_unguarded_fdopen_calls(ROOT), [])


if __name__ == "__main__":
    unittest.main()
