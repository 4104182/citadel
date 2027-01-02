from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import MappingProxyType

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from citadel.hashing import arguments_hash


class ArgumentsHashMappingTests(unittest.TestCase):
    def test_dict_and_mapping_proxy_match(self) -> None:
        self.assertEqual(
            arguments_hash({"a": 1, "b": 2}),
            arguments_hash(MappingProxyType({"b": 2, "a": 1})),
        )

    def test_non_mapping_inputs_raise_type_error(self) -> None:
        for bad in (None, [], ["a", 1], "{}", 123):
            with self.subTest(bad=bad), self.assertRaises(TypeError):
                arguments_hash(bad)  # type: ignore[arg-type]

    def test_non_finite_float_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            arguments_hash({"x": float("nan")})


if __name__ == "__main__":
    unittest.main()
