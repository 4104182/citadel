"""Single-use approval references.

The API records an approval in the append-only audit ledger and signals only
that record's id; the operator resolves the id back to the decision. Temporal
history therefore carries no bearer credential, and a reference is consumed
exactly once by the operator's `approval_tokens` table.
"""

from __future__ import annotations

import json
import math
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from citadel.db import tenant_connection
from citadel.hashing import arguments_hash
from citadel.identity import IdentityError


@dataclass(frozen=True)
class ApprovalClaims:
    tenant_id: str
    run_id: str
    tool: str
    arguments_hash: str
    approver: str
    ref: str


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {value}")


def validate_approval(
    record: Mapping[str, Any],
    *,
    created_at: float,
    tenant_id: str,
    ref: str,
    run_id: str,
    tool: str,
    arguments: Mapping[str, Any],
    now: float | None = None,
) -> ApprovalClaims:
    """Turn one audited decision into claims, or refuse. Never a partial answer."""
    if not isinstance(record, Mapping):
        raise IdentityError("approval record must be a mapping")
    if record.get("decision") != "approved":
        raise IdentityError("approval was not granted")
    approver = record.get("approver")
    if not isinstance(approver, str) or not approver.strip():
        raise IdentityError("approval names no approver")
    if record.get("run_id") != run_id:
        raise IdentityError("approval was issued for another run")
    if record.get("tool") != tool:
        raise IdentityError("approval was issued for another tool")
    if record.get("args_hash") != arguments_hash(arguments):
        raise IdentityError("approval does not match these arguments")
    ttl = record.get("ttl")
    if isinstance(ttl, bool) or not isinstance(ttl, int) or ttl <= 0:
        raise IdentityError("approval has no usable lifetime")
    current = time.time() if now is None else now
    if (
        isinstance(created_at, bool)
        or not isinstance(created_at, (int, float))
        or not math.isfinite(created_at)
        or isinstance(current, bool)
        or not isinstance(current, (int, float))
        or not math.isfinite(current)
    ):
        raise IdentityError("approval has no usable timestamp")
    if current > created_at + ttl:
        raise IdentityError("approval expired")

    return ApprovalClaims(
        tenant_id=tenant_id,
        run_id=str(record["run_id"]),
        tool=str(record["tool"]),
        arguments_hash=str(record["args_hash"]),
        approver=approver,
        ref=ref,
    )


def resolve_approval(
    *,
    dsn: str,
    tenant_id: str,
    ref: str,
    run_id: str,
    tool: str,
    arguments: Mapping[str, Any],
    now: float | None = None,
) -> ApprovalClaims:
    """Load the approval the audit ledger holds under ``ref`` and validate it."""
    try:
        uuid.UUID(ref)
    except (ValueError, TypeError, AttributeError) as exc:
        raise IdentityError("approval reference is not valid") from exc
    with tenant_connection(dsn, tenant_id) as conn:
        row = conn.execute(
            "SELECT payload, EXTRACT(EPOCH FROM created_at) FROM audit_events"
            " WHERE id = %s::uuid AND tenant_id = %s AND event_type = 'approval.decision'",
            (ref, tenant_id),
        ).fetchone()
    if row is None:
        raise IdentityError("no approval for that reference")
    if isinstance(row[0], Mapping):
        payload = row[0]
    else:
        try:
            payload = json.loads(row[0], parse_constant=_reject_json_constant)
        except (TypeError, ValueError) as exc:
            raise IdentityError("approval record is malformed") from exc
    raw_created_at = row[1]
    if isinstance(raw_created_at, bool):
        raise IdentityError("approval has no usable timestamp")
    try:
        created_at = float(raw_created_at)
    except (TypeError, ValueError) as exc:
        raise IdentityError("approval has no usable timestamp") from exc
    return validate_approval(
        payload,
        created_at=created_at,
        tenant_id=tenant_id,
        ref=ref,
        run_id=run_id,
        tool=tool,
        arguments=arguments,
        now=now,
    )
