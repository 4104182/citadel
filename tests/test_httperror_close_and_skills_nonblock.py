from __future__ import annotations

import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock
import urllib.error

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, url: str, code: int) -> None:
        super().__init__(url, code, "err", {}, io.BytesIO(b"error"))
        self.closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


def _load(name: str, rel: str, stubs: dict[str, types.ModuleType] | None = None):
    with mock.patch.dict(sys.modules, stubs or {}):
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod


class HttpErrorCloseAndSkillsNonblockTests(unittest.TestCase):
    def test_doctor_http_check_closes_http_error(self) -> None:
        stub_tools_mcp = types.ModuleType("citadel.tools.mcp")
        stub_tools_mcp.McpConfigError = RuntimeError
        stub_tools_mcp.McpUnavailable = RuntimeError
        stub_tools_mcp.from_env = lambda *a, **kw: None
        stub_tools = types.ModuleType("citadel.tools")
        stub_tools.__path__ = []
        stub_tools.mcp = stub_tools_mcp
        doctor = _load(
            "citadel_doctor_test_mod",
            "src/citadel/cli/doctor.py",
            {"citadel.tools": stub_tools, "citadel.tools.mcp": stub_tools_mcp},
        )
        err = _TrackingHTTPError("http://127.0.0.1:18000/health", 503)
        with mock.patch.object(doctor, "reachable", side_effect=err):
            result = doctor._http_check("api", "http://127.0.0.1:18000/health", "hint")
        self.assertTrue(err.closed)
        self.assertEqual(result.status, doctor.DOWN)
        self.assertIn("HTTP 503", result.detail)

    def test_online_call_closes_http_error(self) -> None:
        stub_evals = types.ModuleType("citadel.evals")
        stub_evals.__path__ = []
        for mod_name in ("baseline", "graders", "schema"):
            m = types.ModuleType(f"citadel.evals.{mod_name}")
            for attr in ("Row", "Grade", "Case", "grade", "check_events", "TIERS", "TIERS"):
                setattr(m, attr, object)
            setattr(stub_evals, mod_name, m)
        stub_evals.schema.TIERS = ()
        online = _load(
            "citadel_evals_online_test_mod",
            "src/citadel/evals/online.py",
            {
                "citadel.evals": stub_evals,
                "citadel.evals.baseline": stub_evals.baseline,
                "citadel.evals.graders": stub_evals.graders,
                "citadel.evals.schema": stub_evals.schema,
            },
        )
        err = _TrackingHTTPError("http://127.0.0.1:5000/api", 500)
        ep = online.Endpoint(tracking_uri="http://127.0.0.1:5000", experiment_id="1")
        with self.assertRaises(online.DatasetError):
            online._call(
                "POST",
                "/api",
                {},
                endpoint=ep,
                opener=lambda *a, **kw: (_ for _ in ()).throw(err),
            )
        self.assertTrue(err.closed)

    def test_skills_read_nofollow_rejects_fifo_nonblocking(self) -> None:
        skills = _load("citadel_skills_test_mod", "src/citadel/skills.py")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "skill.md"
            os.mkfifo(fifo)
            with self.assertRaises(skills.SkillPackError):
                skills._read_nofollow(fifo)


if __name__ == "__main__":
    unittest.main()
