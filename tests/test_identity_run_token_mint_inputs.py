"""Regression tests for input validation in run_token.mint_run_token and verify_run_token."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any


def _load_run_token() -> tuple[types.ModuleType, type[RuntimeError]]:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "identity" / "run_token.py"
    name = "_citadel_identity_run_token_mint_inputs_test_mod"

    names = [
        "jwt",
        "cryptography",
        "cryptography.hazmat",
        "cryptography.hazmat.primitives",
        "cryptography.hazmat.primitives.asymmetric",
        "cryptography.hazmat.primitives.asymmetric.ed25519",
        "cryptography.hazmat.primitives.serialization",
        "citadel",
        "citadel.identity",
        "citadel.identity.keycloak",
        name,
    ]
    saved = {mod_name: sys.modules.get(mod_name) for mod_name in names}

    try:
        mod_jwt = types.ModuleType("jwt")
        mod_jwt.PyJWTError = type("PyJWTError", (Exception,), {})
        mod_jwt.decode = lambda *args, **kwargs: {
            "tenant": "lab-a",
            "run_id": "r1",
            "sub": "u1",
            "agent": "planner",
            "risk_tier": "T0",
            "scopes": ["read"],
        }
        mod_jwt.encode = lambda claims, *args, **kwargs: claims

        mod_crypto = types.ModuleType("cryptography")
        mod_hazmat = types.ModuleType("cryptography.hazmat")
        mod_prims = types.ModuleType("cryptography.hazmat.primitives")
        mod_asym = types.ModuleType("cryptography.hazmat.primitives.asymmetric")
        mod_ed = types.ModuleType("cryptography.hazmat.primitives.asymmetric.ed25519")
        mod_ed.Ed25519PrivateKey = object
        mod_ed.Ed25519PublicKey = object
        mod_ser = types.ModuleType("cryptography.hazmat.primitives.serialization")
        mod_ser.load_der_private_key = lambda *args, **kwargs: None
        mod_ser.load_der_public_key = lambda *args, **kwargs: None

        identity_error = type("IdentityError", (RuntimeError,), {})
        pkg_citadel = types.ModuleType("citadel")
        pkg_identity = types.ModuleType("citadel.identity")
        mod_kc = types.ModuleType("citadel.identity.keycloak")
        mod_kc.IdentityError = identity_error
        mod_kc.Principal = object

        sys.modules["jwt"] = mod_jwt
        sys.modules["cryptography"] = mod_crypto
        sys.modules["cryptography.hazmat"] = mod_hazmat
        sys.modules["cryptography.hazmat.primitives"] = mod_prims
        sys.modules["cryptography.hazmat.primitives.asymmetric"] = mod_asym
        sys.modules["cryptography.hazmat.primitives.asymmetric.ed25519"] = mod_ed
        sys.modules["cryptography.hazmat.primitives.serialization"] = mod_ser
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.identity"] = pkg_identity
        sys.modules["citadel.identity.keycloak"] = mod_kc

        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module, identity_error
    finally:
        for mod_name, old in saved.items():
            if old is None:
                sys.modules.pop(mod_name, None)
            else:
                sys.modules[mod_name] = old


class TestRunTokenMintInputs(unittest.TestCase):
    def _mint(self, mod: types.ModuleType, **overrides: Any) -> Any:
        principal = overrides.pop(
            "principal",
            types.SimpleNamespace(tenant_id="lab-a", user_id="u1", roles=frozenset()),
        )
        kwargs: dict[str, Any] = {
            "agent_id": "planner",
            "scopes": frozenset({"read"}),
            "risk_tier": "T0",
            "private_key": object(),
            "audiences": frozenset({mod.API_AUDIENCE}),
        }
        kwargs.update(overrides)
        return mod.mint_run_token(principal, **kwargs)

    def test_valid_mint_succeeds(self) -> None:
        mod, _ = _load_run_token()
        claims, ctx = self._mint(mod)
        self.assertEqual(claims["aud"], [mod.API_AUDIENCE])
        self.assertEqual(ctx.user_id, "u1")

    def test_rejects_bare_string_or_blank_audiences(self) -> None:
        mod, identity_error = _load_run_token()
        for bad in ("citadel.api", b"citadel.api", frozenset({""}), frozenset({"   "})):
            with self.subTest(audiences=bad):
                with self.assertRaises(identity_error):
                    self._mint(mod, audiences=bad)

    def test_rejects_invalid_user_agent_or_risk_tier(self) -> None:
        mod, identity_error = _load_run_token()
        with self.assertRaises(identity_error):
            self._mint(
                mod,
                principal=types.SimpleNamespace(tenant_id="lab-a", user_id="  ", roles=frozenset()),
            )
        for bad in ("", "   ", 123):
            with self.subTest(field="agent_id", value=bad):
                with self.assertRaises(identity_error):
                    self._mint(mod, agent_id=bad)
            with self.subTest(field="risk_tier", value=bad):
                with self.assertRaises(identity_error):
                    self._mint(mod, risk_tier=bad)

    def test_rejects_bare_string_scopes(self) -> None:
        mod, identity_error = _load_run_token()
        with self.assertRaises(identity_error):
            self._mint(mod, scopes="read")

    def test_verify_rejects_blank_audience(self) -> None:
        mod, identity_error = _load_run_token()
        for bad in ("", "   "):
            with self.subTest(audience=bad):
                with self.assertRaises(identity_error):
                    mod.verify_run_token("tok", object(), audience=bad)


if __name__ == "__main__":
    unittest.main()
