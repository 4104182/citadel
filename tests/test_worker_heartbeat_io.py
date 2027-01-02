from __future__ import annotations

import importlib.util
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "worker.py"


def _stub(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _load_module():
    stubs = {
        "temporalio": _stub("temporalio"),
        "temporalio.client": _stub("temporalio.client", Client=object),
        "temporalio.worker": _stub("temporalio.worker", Worker=object),
        "citadel.dlp": _stub("citadel.dlp", trace_gate=lambda: None),
        "citadel.metrics": _stub("citadel.metrics", serve=lambda port: None),
        "citadel.telemetry": _stub("citadel.telemetry", configure=lambda *a, **kw: None),
        "citadel.audit": _stub("citadel.audit", AuditLedger=object),
        "citadel.env": _stub("citadel.env", secret=lambda key: ""),
        "citadel.policy": _stub("citadel.policy", RelationChecker=object, RunStore=object),
        "citadel.policy.openfga": _stub("citadel.policy.openfga", build_checker=lambda *a, **kw: None),
        "citadel.runs": _stub("citadel.runs", PostgresRunStore=object),
        "citadel.workflows": _stub(
            "citadel.workflows",
            activities=_stub("citadel.workflows.activities"),
            eval_activities=_stub("citadel.workflows.eval_activities"),
            evals=_stub("citadel.workflows.evals"),
            model_step=_stub("citadel.workflows.model_step"),
            orchestrator=_stub("citadel.workflows.orchestrator"),
            specialist=_stub("citadel.workflows.specialist"),
        ),
        "citadel.workflows.types": _stub("citadel.workflows.types", WORKER_QUEUES={}),
    }
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("worker_heartbeat_io_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class _StopAfterOneWait:
    def __init__(self) -> None:
        self._calls = 0

    def wait(self, timeout: float) -> bool:
        self._calls += 1
        return self._calls > 1


class TestWorkerHeartbeatAtomicWrite(unittest.TestCase):
    def test_beat_refuses_symlink_heartbeat(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "target.txt"
            target.write_text("original", encoding="utf-8")
            link = tmp_path / "citadel-heartbeat"
            link.symlink_to(target)

            with mock.patch.object(mod, "HEARTBEAT", link):
                with self.assertRaises(ValueError):
                    mod._beat(_StopAfterOneWait())

            self.assertEqual(target.read_text(encoding="utf-8"), "original")

    def test_beat_writes_regular_file_atomically_and_leaves_no_temp_file(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            hb = tmp_path / "citadel-heartbeat"

            with mock.patch.object(mod, "HEARTBEAT", hb):
                mod._beat(_StopAfterOneWait())

            self.assertTrue(hb.is_file())
            float(hb.read_text(encoding="utf-8"))
            self.assertEqual(list(tmp_path.iterdir()), [hb])


if __name__ == "__main__":
    unittest.main()
