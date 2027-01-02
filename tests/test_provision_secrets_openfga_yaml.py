import os
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "provision-secrets.sh"

_BASE_ENV = {
    "CITADEL_DB_DSN": "postgresql://citadel_app:pw@postgres:5432/citadel",
    "CITADEL_RUN_TOKEN_PRIVATE_KEY": "k",
    "CITADEL_CONSOLE_SESSION_KEY": "k",
    "GH_WRITE_TOKEN": "t",
    "GH_READ_TOKEN": "t",
    "POSTGRES_PASSWORD": "p",
    "CITADEL_DB_PASSWORD": "p",
    "KEYCLOAK_DB_PASSWORD": "p",
    "TEMPORAL_DB_PASSWORD": "p",
    "OPENFGA_DB_PASSWORD": "p",
    "KEYCLOAK_ADMIN_PASSWORD": "p",
    "OMNIROUTE_JWT_SECRET": "s",
    "OMNIROUTE_API_KEY_SECRET": "s",
    "OMNIROUTE_STORAGE_ENCRYPTION_KEY": "s",
    "OMNIROUTE_ADMIN_PASSWORD": "p",
    "OMNIROUTE_API_KEY": "k",
    "QDRANT_API_KEY": "k",
    "QDRANT_READ_ONLY_API_KEY": "k",
    "CITADEL_METRICS_TOKEN": "m",
    "GRAFANA_ADMIN_PASSWORD": "g",
}


def _parse_single_key(text: str) -> str:
    if yaml is not None:
        data = yaml.safe_load(text)
        assert isinstance(data, dict), f"unexpected YAML root: {data!r}"
        keys = data["authn"]["preshared"]["keys"]
        assert isinstance(keys, list) and len(keys) == 1
        return keys[0]
    lines = text.splitlines()
    assert lines[:4] == [
        "authn:",
        "  method: preshared",
        "  preshared:",
        "    keys:",
    ], f"unexpected header: {lines!r}"
    assert len(lines) == 5, f"expected single key line, got: {lines!r}"
    line = lines[4]
    assert line.startswith('      - "') and line.endswith('"'), f"bad line: {line!r}"
    raw = line[len('      - "') : -1]
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\":
            if i + 1 >= len(raw) or raw[i + 1] not in ("\\", '"'):
                raise ValueError(f"invalid escape in YAML string: {raw!r}")
            out.append(raw[i + 1])
            i += 2
        elif ch == '"':
            raise ValueError(f"unescaped quote in YAML string: {raw!r}")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _run_provision(secrets_dir: Path, token: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(_BASE_ENV)
    env["CITADEL_SECRETS_DIR"] = str(secrets_dir)
    env["OPENFGA_API_TOKEN"] = token
    return subprocess.run(
        ["bash", str(SCRIPT)],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


class ProvisionSecretsOpenFgaYamlTests(unittest.TestCase):
    def test_plain_token_roundtrips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sec = Path(tmp)
            proc = _run_provision(sec, "plain-token-123")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            cfg = (sec / "openfga_config").read_text(encoding="utf-8")
            self.assertEqual(_parse_single_key(cfg), "plain-token-123")

    def test_token_with_quotes_and_backslashes_is_escaped(self) -> None:
        token = 'tok\\with"quotes\\and"more'
        with tempfile.TemporaryDirectory() as tmp:
            sec = Path(tmp)
            proc = _run_provision(sec, token)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            cfg = (sec / "openfga_config").read_text(encoding="utf-8")
            self.assertEqual(_parse_single_key(cfg), token)

    def test_token_with_newline_is_rejected(self) -> None:
        token = 'good"\n  extra_key: injected\n  - "tail'
        with tempfile.TemporaryDirectory() as tmp:
            sec = Path(tmp)
            proc = _run_provision(sec, token)
            self.assertNotEqual(proc.returncode, 0, "newline in OPENFGA_API_TOKEN must fail")

    def test_token_with_carriage_return_is_rejected(self) -> None:
        token = "good\rbad"
        with tempfile.TemporaryDirectory() as tmp:
            sec = Path(tmp)
            proc = _run_provision(sec, token)
            self.assertNotEqual(proc.returncode, 0, "CR in OPENFGA_API_TOKEN must fail")


if __name__ == "__main__":
    unittest.main()
