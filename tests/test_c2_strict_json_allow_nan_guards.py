import ast
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TARGET_FILES = (
    REPO_ROOT / "src" / "citadel" / "workflows" / "activities.py",
    REPO_ROOT / "src" / "citadel" / "evals" / "online.py",
    REPO_ROOT / "scripts" / "build-calibration-sample.py",
    REPO_ROOT / "scripts" / "read-eval-samples.py",
    REPO_ROOT / "src" / "citadel" / "approval_requests.py",
    REPO_ROOT / "src" / "citadel" / "policy" / "drift.py",
    REPO_ROOT / "src" / "citadel" / "ui" / "app.py",
    REPO_ROOT / Path("fuzz", "fuzz_targets.py"),
    REPO_ROOT / Path("scripts", "bootstrap-identity.py"),
    REPO_ROOT / Path("scripts", "cohens_kappa.py"),
    REPO_ROOT / Path("scripts", "debug-run.py"),
    REPO_ROOT / Path("scripts", "judge-sample.py"),
    REPO_ROOT / Path("scripts", "label-merge.py"),
    REPO_ROOT / Path("scripts", "label-sheet.py"),
    REPO_ROOT / Path("scripts", "mlflow-gateway-bootstrap.py"),
    REPO_ROOT / Path("scripts", "model_smoke.py"),
    REPO_ROOT / Path("scripts", "record-plan-history.py"),
    REPO_ROOT / Path("scripts", "start-run.py"),
    REPO_ROOT / Path("scripts", "strip-suppressed-sarif.py"),
    REPO_ROOT / Path("src", "citadel", "api", "app.py"),
    REPO_ROOT / Path("src", "citadel", "audit.py"),
    REPO_ROOT / Path("src", "citadel", "cache.py"),
    REPO_ROOT / Path("src", "citadel", "cli", "console.py"),
    REPO_ROOT / Path("src", "citadel", "dlp.py"),
    REPO_ROOT / Path("src", "citadel", "evals", "baseline.py"),
    REPO_ROOT / Path("src", "citadel", "evals", "recorder.py"),
    REPO_ROOT / Path("src", "citadel", "evals", "rubric.py"),
    REPO_ROOT / Path("src", "citadel", "evals", "runner.py"),
    REPO_ROOT / Path("src", "citadel", "evals", "schema.py"),
    REPO_ROOT / Path("src", "citadel", "hashing.py"),
    REPO_ROOT / Path("src", "citadel", "limits.py"),
    REPO_ROOT / Path("src", "citadel", "mlflow_bootstrap.py"),
    REPO_ROOT / Path("src", "citadel", "model", "client.py"),
    REPO_ROOT / Path("src", "citadel", "model", "loop.py"),
    REPO_ROOT / Path("src", "citadel", "operator", "app.py"),
    REPO_ROOT / Path("src", "citadel", "plans.py"),
    REPO_ROOT / Path("src", "citadel", "policy", "bootstrap.py"),
    REPO_ROOT / Path("src", "citadel", "prompts.py"),
    REPO_ROOT / Path("src", "citadel", "research", "client.py"),
)


class CitadelStrictJsonAllowNanTests(unittest.TestCase):
    def test_target_files_disallow_nan(self):
        violations = []
        for path in TARGET_FILES:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "json"
                    and node.func.attr in ("dump", "dumps")
                ):
                    kws = {k.arg: k.value for k in node.keywords if k.arg is not None}
                    if "allow_nan" not in kws or not (
                        isinstance(kws["allow_nan"], ast.Constant) and kws["allow_nan"].value is False
                    ):
                        rel = path.relative_to(REPO_ROOT)
                        violations.append(f"{rel}:{node.lineno}: json.{node.func.attr}")
        self.assertEqual(violations, [], f"Missing allow_nan=False: {violations}")


if __name__ == "__main__":
    unittest.main()
