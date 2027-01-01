"""A time limit in an operator script must end in an answer, not in a traceback.

Every `subprocess` call in `scripts/` names a `timeout`. Three of them sit where the
limit itself decides what the operator learns: the hourly drift check, the run
report, and the ingest that embeds the corpus.
"""

from __future__ import annotations

import ast
import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> ModuleType:
    script = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _hang(*args: object, **kwargs: object) -> None:
    raise subprocess.TimeoutExpired(cmd="stub", timeout=float(str(kwargs.get("timeout") or 1)))


def test_a_drift_check_that_hangs_still_raises_the_alert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A store that never answers is "could not compare", and someone has to hear it."""
    cli = _load("policy-drift-alert")
    monkeypatch.setattr(cli.subprocess, "run", _hang)
    alerts: list[tuple[str, str]] = []
    pushed: list[int] = []

    code = cli.main(
        check=lambda: cli.run_check(ROOT),
        notify=lambda priority, message: alerts.append((priority, message)),
        push_metrics=pushed.append,
    )

    assert code == 2
    assert [priority for priority, _ in alerts] == ["err"]
    assert pushed == [2], "the metric has to say the check failed"


def test_a_stuck_logger_does_not_lose_the_alert(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = _load("policy-drift-alert")
    monkeypatch.setattr(cli.subprocess, "run", _hang)

    cli.syslog("crit", "POLICY DRIFT")

    assert "POLICY DRIFT" in capsys.readouterr().err


def test_debug_run_names_what_did_not_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    debug_run = _load("debug-run")
    monkeypatch.setattr(debug_run.subprocess, "run", _hang)

    with pytest.raises(debug_run.Unavailable, match="postgres did not answer"):
        debug_run.compose("postgres", "true")
    with pytest.raises(debug_run.Unavailable, match="the comment may be posted"):
        debug_run.post_issue(7, "body")


def test_the_ingest_has_no_time_limit() -> None:
    """It embeds the whole corpus, then prunes; a limit would stop it between the two."""
    source = (ROOT / "scripts" / "knowledge-sync.py").read_text(encoding="utf-8")
    limits = [
        keyword.value.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and '"ingest"' in (ast.get_source_segment(source, node) or "")
        for keyword in node.keywords
        if keyword.arg == "timeout" and isinstance(keyword.value, ast.Constant)
    ]

    assert limits == [None]
