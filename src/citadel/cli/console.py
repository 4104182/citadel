"""The exit codes and the one place a subcommand decides between a person and a pipe.

The half of the ADR-026 contract every subcommand shares lives here, next to the package
instead of in it, so `doctor` can import it without importing `citadel.cli` — the package
that imports `doctor` (#360).
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from typing import Final

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2
EXIT_REFUSED: Final = 3
EXIT_UNAVAILABLE: Final = 4


def emit(payload: Mapping[str, object], *, as_json: bool, text: str) -> None:
    """The one place a subcommand decides between a person and a pipe."""
    if not isinstance(as_json, bool):
        raise TypeError(f"as_json must be a bool, got {type(as_json).__name__}")
    if as_json:
        if not isinstance(payload, Mapping):
            raise TypeError(f"payload must be a Mapping, got {type(payload).__name__}")
        print(json.dumps(dict(payload), indent=2, sort_keys=True, allow_nan=False))
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    sys.stdout.flush()
