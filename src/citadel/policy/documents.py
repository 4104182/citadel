"""The identity of a knowledge document in the policy store.

OpenFGA object ids may not contain `:` or `@`, and a corpus URI does
(`fs:runbooks/x.md`, `gh:repo@main:docs/x.md`). The id is therefore the URI
base64url-encoded, which is legal, lossless and reversible; the tag the chunks
carry stays `doc:<uri>`, so the two never have to be decoded by a reader of the
ledger.

Measured on the live store: `document:fs:runbooks/x.md` is refused with
`invalid 'object' field format`, `document:fs/runbooks/x.md` is accepted, and
`document:gh/repo@main:path/x.md` is refused on the `@`.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Final

PREFIX: Final = "document:"
_BASE64URL_RE: Final = re.compile(r"^[A-Za-z0-9_-]+$")


def object_id(uri: str) -> str:
    """The OpenFGA object for one corpus URI."""
    if not uri or not uri.strip():
        raise ValueError("uri must be a non-empty string")
    encoded = base64.urlsafe_b64encode(uri.encode("utf-8")).decode("ascii").rstrip("=")
    return f"{PREFIX}{encoded}"


def uri_of(object_name: str) -> str:
    """The corpus URI an object names, so it can become a `doc:` tag."""
    if not object_name.startswith(PREFIX):
        raise ValueError(f"object name must start with {PREFIX!r}: {object_name!r}")
    encoded = object_name.removeprefix(PREFIX)
    if not _BASE64URL_RE.fullmatch(encoded):
        raise ValueError(f"object name must carry unpadded base64url: {object_name!r}")
    padded = encoded + "=" * (-len(encoded) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise ValueError(f"object name is not valid base64url: {object_name!r}") from exc
    return raw.decode("utf-8")
