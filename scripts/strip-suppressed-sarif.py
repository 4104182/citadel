"""Drop the results Semgrep suppressed in source before the SARIF is uploaded.

`semgrep scan` honours `# nosemgrep`: with a justified exception in place it reported
`Ran 211 rules on 207 files: 0 findings`. It still wrote that result into the SARIF with
`suppressions: [{"kind": "inSource"}]`, and code scanning does not read the field - so the
suppressed finding arrived as an open alert (#42) that no amount of code could close.

The upload should carry what the scan stands behind. Run it between the scan and
`upload-sarif`:

    python3 scripts/strip-suppressed-sarif.py semgrep.sarif
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

MAX_SARIF_BYTES = 32 * 1024 * 1024


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {value}")


def _read_regular_text(path: Path, limit: int = MAX_SARIF_BYTES) -> str:
    """Read bounded UTF-8 text from a regular file without following symlinks or blocking."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"path is not a regular file: {path}")
        handle = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"file exceeds {limit} bytes: {path}")
    return raw.decode("utf-8")


def _write_atomic(path: Path, content: str) -> None:
    """Write UTF-8 text to a temporary file in the same directory and replace atomically."""
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".part")
    try:
        try:
            handle = os.fdopen(fd, "w", encoding="utf-8")
        except BaseException:
            with contextlib.suppress(OSError):
                os.close(fd)
            raise
        with handle:
            handle.write(content)
        os.replace(name, path)
    except BaseException:
        with contextlib.suppress(OSError):
            Path(name).unlink(missing_ok=True)
        raise


def strip(document: dict[str, Any]) -> int:
    """Remove every result carrying a `suppressions` entry, in place. Returns the count."""
    dropped = 0
    for run in document.get("runs", []):
        results = run.get("results", [])
        kept = [result for result in results if not result.get("suppressions")]
        dropped += len(results) - len(kept)
        run["results"] = kept
    return dropped


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: strip-suppressed-sarif.py <sarif file>", file=sys.stderr)
        return 2
    path = Path(argv[1])
    try:
        raw = _read_regular_text(path)
    except FileNotFoundError:
        # The scan step failed before writing anything. Say so and leave the exit code
        # alone: this script is not the reason the job is red.
        print(f"no {path} to clean; nothing was uploaded from it")
        return 0
    document: dict[str, Any] = json.loads(raw, parse_constant=_reject_json_constant)
    dropped = strip(document)
    _write_atomic(path, json.dumps(document, allow_nan=False))
    print(f"suppressed results dropped: {dropped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
