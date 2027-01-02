"""Command allowlist: the authorisation layer in front of every CLI call.

Default deny. A command must match a versioned entry exactly: the binary, a
required argv prefix, a closed set of flags, and a bounded number of
positional arguments. Nothing is ever passed to a shell.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

# Python 3.12+ target; the python37 compatibility rule does not apply.
# nosemgrep: python.lang.compatibility.python37.python37-compatibility-importlib2
from importlib import resources
from typing import Any

# Any of these in a token means the caller is trying to build a second command.
_FORBIDDEN = re.compile(r"[;|&$`<>\n\r\x00]")
_FLAG_WITH_VALUE = re.compile(r"^(?P<flag>--?[A-Za-z0-9-]+)=(?P<value>.*)$")
# The one comparison a command may carry: `gh search repos --stars >1000`. It is
# permitted only as the value of --stars and only as comparator plus digits, so
# `<` and `>` stay refused everywhere else (no redirection, no second command).
_NUMERIC_FILTER = re.compile(r"^[<>]=?\d{1,9}$")
# The compare endpoint names a git range, and the range separator is `...`.
# That `..` is syntax, not a filesystem escape, so it is allowed only in a token
# that has the fixed compare shape - one `repos/<owner>/<repo>/compare/` prefix
# and dot-free segments around it - and only for `gh api` (issue #90). The shape
# is parsed, not matched by one nested expression: a single regex over an
# attacker-length token is the polynomial-ReDoS shape CodeQL flags.
_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
_REF = re.compile(r"^[A-Za-z0-9_.:/-]+$")
# Flags whose value is written by the operator rather than supplied by a caller:
# a PR body travels as a file, so the argv can name an absolute path without a
# caller ever naming one. Only the flags in this set get that allowance, and the
# value still may not travel, hide a metacharacter, or look like anything other
# than the file the operator writes.
_SYSTEM_PATH_FLAGS = frozenset({"--body-file"})
_OPERATOR_PATH = re.compile(r"^/[A-Za-z0-9_./-]+\.txt$")


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {value}")


class CommandDenied(Exception):
    """Raised when a command is not on the allowlist. Never downgraded to allow."""


@dataclass(frozen=True)
class AllowedCommand:
    id: str
    agent: str
    tier: str
    argv: tuple[str, ...]
    flags: frozenset[str]
    flags_with_value: frozenset[str]
    max_positional: int
    # "definitive" = output discloses secrets by design, "possible" = may.
    content_risk: str | None = None
    # Transport cap for this command's output, when the default would cut the thing
    # a caller actually asked for. A diff is the body; a log is a stream you grep.
    output_limit: int | None = None



def _parse_int(value: Any, *, field: str, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{field} must be an integer >= {minimum}")
    return value


def load_allowlist() -> tuple[AllowedCommand, ...]:
    raw: dict[str, Any] = json.loads(
        resources.files("citadel.tools").joinpath("commands.json").read_text(encoding="utf-8"),
        parse_constant=_reject_json_constant,
    )
    return tuple(
        AllowedCommand(
            id=entry["id"],
            agent=entry["agent"],
            tier=entry["tier"],
            argv=tuple(entry["argv"]),
            flags=frozenset(entry.get("flags", [])),
            flags_with_value=frozenset(entry.get("flags_with_value", [])),
            max_positional=_parse_int(
                entry.get("max_positional", 0), field="max_positional", minimum=0
            ),
            content_risk=entry.get("content_risk"),
            output_limit=(
                None
                if entry.get("output_limit") is None
                else _parse_int(entry["output_limit"], field="output_limit", minimum=1)
            ),
        )
        for entry in raw["commands"]
    )


def _validate_operator_path(flag: str, flag_value: object) -> None:
    if (
        not isinstance(flag_value, str)
        or not _OPERATOR_PATH.fullmatch(flag_value)
        or ".." in flag_value
    ):
        raise CommandDenied(f"the value of {flag} must be the operator's own file")


def _check_operator_path(tokens: Sequence[str], index: int) -> int:
    """Validate the value of a system path flag; return how many tokens it spans.

    The value is the operator's file, not an argument. It may be absolute; it may
    not travel, carry a metacharacter, or be anything but the `.txt` this codebase
    writes. The flag itself is one token, its value is the next, so the caller walks
    past two.
    """
    flag = tokens[index]
    flag_value = tokens[index + 1] if index + 1 < len(tokens) else ""
    _validate_operator_path(flag, flag_value)
    return 2


def _is_star_filter(tokens: Sequence[str], index: int) -> bool:
    """Whether this token is the bounded comparator of a `--stars` value."""
    return (
        index > 0 and tokens[index - 1] == "--stars" and bool(_NUMERIC_FILTER.fullmatch(tokens[index]))
    )


def _is_repo_segment(value: str) -> bool:
    return bool(_SEGMENT.fullmatch(value)) and ".." not in value


def _is_range(basehead: str) -> bool:
    base, separator, head = basehead.partition("...")
    if not separator or ".." in base or ".." in head:
        return False
    return bool(_REF.fullmatch(base) and _REF.fullmatch(head))


def _is_compare_range(tokens: Sequence[str], index: int) -> bool:
    """Whether this token is the one `BASE...HEAD` range git syntax needs."""
    if tuple(tokens[:2]) != ("gh", "api"):
        return False
    try:
        prefix, owner, repo, compare, basehead = tokens[index].split("/", 4)
    except ValueError:
        return False
    if prefix != "repos" or compare != "compare":
        return False
    return _is_repo_segment(owner) and _is_repo_segment(repo) and _is_range(basehead)


def _step(tokens: Sequence[str], index: int) -> int:
    """Validate the token at `index`; return how many tokens it spans."""
    token = tokens[index]
    if not isinstance(token, str):
        raise CommandDenied(f"non-string token at position {index}")
    if token in _SYSTEM_PATH_FLAGS:
        return _check_operator_path(tokens, index)
    pair = _FLAG_WITH_VALUE.match(token)
    if pair and pair.group("flag") in _SYSTEM_PATH_FLAGS:
        _validate_operator_path(pair.group("flag"), pair.group("value"))
        return 1
    if _is_star_filter(tokens, index):
        return 1
    if _FORBIDDEN.search(token):
        raise CommandDenied(f"shell metacharacter in argument {index}")
    # The fixed compare shape keeps this `..` out of any path a file command reads.
    if (token.startswith("/") or ".." in token) and not _is_compare_range(tokens, index):
        raise CommandDenied(f"path traversal or absolute path in argument {index}")
    return 1


def _check_tokens(tokens: Sequence[str]) -> None:
    """Reject what cannot be a single argv token, without repeating it back.

    Both callers return this string in a 403 body, so quoting the token would be
    the one path where an argument reaches a caller, a log line and a transcript
    without meeting the DLP gate. Position and class are what make it actionable.
    """
    if not tokens:
        raise CommandDenied("empty command")
    index = 0
    while index < len(tokens):
        index += _step(tokens, index)


def _matches(entry: AllowedCommand, tokens: Sequence[str]) -> bool:
    n = len(entry.argv)
    if len(tokens) < n or tuple(tokens[:n]) != entry.argv:
        return False

    positional = 0
    after_double_dash = False
    index = n
    while index < len(tokens):
        token = tokens[index]
        if not after_double_dash and token == "--":
            # Never rewrite arguments for the caller; anything after it is
            # positional and still bounded.
            after_double_dash = True
            index += 1
            continue
        if not after_double_dash and token.startswith("-"):
            if token in entry.flags:
                index += 1
                continue
            pair = _FLAG_WITH_VALUE.match(token)
            if pair and pair.group("flag") in entry.flags_with_value:
                index += 1
                continue
            if token in entry.flags_with_value:
                # Separate-value form: the next token is the value.
                if index + 1 >= len(tokens):
                    raise CommandDenied(f"flag {token} needs a value")
                index += 2
                continue
            raise CommandDenied(f"flag {token!r} is not permitted for {entry.id}")
        positional += 1
        if positional > entry.max_positional:
            raise CommandDenied(f"too many positional arguments for {entry.id}")
        index += 1
    return True


def match(tokens: Sequence[str], *, agent: str) -> AllowedCommand:
    """Return the allowlist entry for these tokens, or raise CommandDenied."""
    _check_tokens(tokens)
    candidates = [entry for entry in load_allowlist() if entry.agent == agent]
    if not candidates:
        raise CommandDenied(f"no allowlisted commands for agent {agent!r}")

    denied: str | None = None
    for entry in candidates:
        try:
            if _matches(entry, tokens):
                return entry
        except CommandDenied as exc:
            denied = str(exc)
    if denied is not None:
        # A prefix matched but the arguments were rejected: report the reason
        # rather than a generic miss, so the audit log is useful.
        raise CommandDenied(denied)
    raise CommandDenied(f"command not allowlisted for {agent}: {' '.join(tokens[:3])}")


def audit_view(command: AllowedCommand, tokens: Sequence[str]) -> dict[str, Any]:
    return {
        "allowlist_id": command.id,
        "agent": command.agent,
        "tier": command.tier,
        "content_risk": command.content_risk,
        "argv": list(tokens),
    }
