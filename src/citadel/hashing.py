"""Canonical hashing shared by approval tokens and trajectory events."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any


def arguments_hash(arguments: Mapping[str, Any]) -> str:
    if not isinstance(arguments, Mapping):
        raise TypeError(f"arguments must be a Mapping, got {type(arguments).__name__}")
    body = json.dumps(dict(arguments), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()
