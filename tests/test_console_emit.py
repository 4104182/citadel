from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import MappingProxyType

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from citadel.cli.console import emit


class ConsoleEmitTests(unittest.TestCase):
    def test_json_mode_accepts_dict_and_mapping_proxy(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            emit(MappingProxyType({"b": 2, "a": 1}), as_json=True, text="ignored")
        self.assertEqual(json.loads(buf.getvalue()), {"a": 1, "b": 2})

    def test_text_mode_adds_single_trailing_newline(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            emit({"a": 1}, as_json=False, text="hello")
        self.assertEqual(buf.getvalue(), "hello\n")

    def test_non_bool_as_json_raises_type_error(self) -> None:
        for bad in ("false", 1, 0, None):
            with self.subTest(bad=bad), self.assertRaises(TypeError):
                emit({"a": 1}, as_json=bad, text="hello")  # type: ignore[arg-type]

    def test_non_mapping_payload_in_json_mode_raises_type_error(self) -> None:
        for bad in (None, [], "str", 42):
            with self.subTest(bad=bad), self.assertRaises(TypeError):
                emit(bad, as_json=True, text="hello")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
