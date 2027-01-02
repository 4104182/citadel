"""Secrets from a mounted file, and the flags that open a service surface.

The Docker API exposes every container's environment to anything that can reach
the socket proxy, so a secret in `Config.Env` is readable by the sandbox. A
Compose secret is mounted as a file and named by `<NAME>_FILE`; the bare
variable stays as the local-development fallback.

`schema_endpoints` lives here because it is the same kind of decision: a value
read from the environment that decides what a process exposes, never a control
a request can influence (issue #233).
"""

from __future__ import annotations

import os
import stat
from typing import Final, TypedDict

# Unset, empty or anything else is off: a typo must not publish a surface.
_TRUTHY = frozenset({"1", "true", "yes", "on"})
MAX_SECRET_BYTES: Final = 64 * 1024


def _read_secret_file(path: str, limit: int = MAX_SECRET_BYTES) -> str:
    """Read a bounded ASCII secret from a regular file without following symlinks or blocking."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"secret path is not a regular file: {path!r}")
        handle = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"secret file exceeds {limit} bytes: {path!r}")
    return raw.decode("ascii").strip()


def secret(name: str) -> str:
    """Return the value named by `<NAME>_FILE`, else `NAME`, else fail."""
    path = os.environ.get(f"{name}_FILE")
    if path:
        return _read_secret_file(path)
    value = os.environ.get(name)
    if not value:
        raise KeyError(name)
    return value


def optional_secret(name: str) -> str:
    """Like `secret`, but an unset optional value is the empty string."""
    try:
        return secret(name)
    except KeyError:
        return ""


class SchemaEndpoints(TypedDict):
    """The three FastAPI keyword arguments this module decides."""

    docs_url: str | None
    redoc_url: str | None
    openapi_url: str | None


def schema_endpoints(*, opt_in: bool) -> SchemaEndpoints:
    """FastAPI keyword arguments for /docs, /redoc and /openapi.json.

    Those paths are answered before any authentication runs and describe every
    route, parameter and model. `opt_in=False` closes them whatever the
    environment says: a service whose callers are containers has no reader for
    its own schema, so a flag it should not have cannot open it. Redoc is never
    served, even where the opt-in exists.
    """
    exposed = opt_in and os.environ.get("CITADEL_EXPOSE_API_DOCS", "").strip().lower() in _TRUTHY
    return {
        "docs_url": "/docs" if exposed else None,
        "redoc_url": None,
        "openapi_url": "/openapi.json" if exposed else None,
    }


def bearer_header(name: str) -> dict[str, str]:
    """A mounted token as a bearer `Authorization` header, or no header.

    The empty case belongs here with the loader: a caller that forgot it would
    send `Bearer ` and turn a missing key into a 401 that reads like a wrong one.
    """
    token = optional_secret(name)
    return {"Authorization": f"Bearer {token}"} if token else {}
