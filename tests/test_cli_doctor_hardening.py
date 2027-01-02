"""Regression tests for compose parsing, HTTPError closing, and empty probes in citadel.cli.doctor."""

from __future__ import annotations

import importlib.util
import io
import pathlib
import subprocess
import sys
import types
import unittest
import urllib.error
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"


def _load_doctor() -> types.ModuleType:
    saved = {
        name: sys.modules.get(name)
        for name in (
            "citadel",
            "citadel.cli",
            "citadel.cli.console",
            "citadel.cli.http",
            "citadel.tools",
            "citadel.tools.mcp",
        )
    }
    try:
        for pkg_name, pkg_path in (
            ("citadel", _SRC / "citadel"),
            ("citadel.cli", _SRC / "citadel" / "cli"),
            ("citadel.tools", _SRC / "citadel" / "tools"),
        ):
            pkg = types.ModuleType(pkg_name)
            pkg.__path__ = [str(pkg_path)]
            sys.modules[pkg_name] = pkg

        console_stub = types.ModuleType("citadel.cli.console")
        console_stub.EXIT_OK = 0
        console_stub.EXIT_UNAVAILABLE = 1
        console_stub.emit = lambda *a, **kw: None
        sys.modules["citadel.cli.console"] = console_stub

        http_stub = types.ModuleType("citadel.cli.http")
        http_stub.reachable = lambda url: 200
        sys.modules["citadel.cli.http"] = http_stub

        mcp_stub = types.ModuleType("citadel.tools.mcp")
        mcp_stub.McpConfigError = type("McpConfigError", (Exception,), {})
        mcp_stub.McpUnavailable = type("McpUnavailable", (Exception,), {})
        mcp_stub.from_env = lambda **kw: None
        sys.modules["citadel.tools.mcp"] = mcp_stub

        spec = importlib.util.spec_from_file_location(
            "citadel_cli_doctor_under_test",
            _SRC / "citadel" / "cli" / "doctor.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


doctor = _load_doctor()


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int) -> None:
        super().__init__(
            url="http://localhost:5000/health",
            code=code,
            msg="err",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b""),
        )
        self.closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


class CliDoctorHardeningTests(unittest.TestCase):
    def test_compose_services_handles_malformed_lines_and_all_stopped(self) -> None:
        malformed = subprocess.CompletedProcess(
            args=["docker", "ps"],
            returncode=0,
            stdout="citadel-api-no-tab\ncitadel-worker\trunning\textra\n",
            stderr="",
        )
        with mock.patch.object(doctor.subprocess, "run", return_value=malformed):
            check = doctor._compose_services()
        self.assertEqual(check.status, doctor.DOWN)

        stopped = subprocess.CompletedProcess(
            args=["docker", "ps"],
            returncode=0,
            stdout="citadel-api\texited\ncitadel-worker\texited\n",
            stderr="",
        )
        with mock.patch.object(doctor.subprocess, "run", return_value=stopped):
            check = doctor._compose_services()
        self.assertEqual(check.status, doctor.DOWN)
        self.assertIn("0/2 running", check.detail)

    def test_compose_services_reports_nonzero_exit_and_oserror(self) -> None:
        failed = subprocess.CompletedProcess(
            args=["docker", "ps"],
            returncode=1,
            stdout="",
            stderr="Cannot connect to the Docker daemon",
        )
        with mock.patch.object(doctor.subprocess, "run", return_value=failed):
            check = doctor._compose_services()
        self.assertEqual(check.status, doctor.DOWN)
        self.assertIn("exited 1", check.detail)

        with mock.patch.object(doctor.subprocess, "run", side_effect=PermissionError("denied")):
            check = doctor._compose_services()
        self.assertEqual(check.status, doctor.DOWN)
        self.assertIn("docker unavailable", check.detail)

    def test_http_check_closes_http_error(self) -> None:
        err = _TrackingHTTPError(503)
        with mock.patch.object(doctor, "reachable", side_effect=err):
            check = doctor._http_check("mlflow", "http://localhost:5000/health", "hint")
        self.assertEqual(check.status, doctor.DOWN)
        self.assertTrue(err.closed)

    def test_run_checks_respects_empty_probes(self) -> None:
        report = doctor.run_checks([])
        self.assertEqual(report.checks, [])
        self.assertTrue(report.healthy)


if __name__ == "__main__":
    unittest.main()
