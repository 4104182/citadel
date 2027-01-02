from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "identity" / "keycloak.py"


class _FakeKeySource:
    def get_signing_key_from_jwt(self, token: str) -> types.SimpleNamespace:
        return types.SimpleNamespace(key="fake-key")


def _load_keycloak(fake_claims: dict[str, object]) -> types.ModuleType:
    fake_jwt = types.ModuleType("jwt")

    def _fake_decode(token: str, key: object, **kwargs: object) -> dict[str, object]:
        return dict(fake_claims)

    fake_jwt.PyJWTError = type("PyJWTError", (Exception,), {})
    fake_jwt.decode = _fake_decode

    with mock.patch.dict(sys.modules, {"jwt": fake_jwt}):
        mod_name = "citadel_identity_keycloak_test"
        sys.modules.pop(mod_name, None)
        spec = importlib.util.spec_from_file_location(mod_name, MODULE_PATH)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load {MODULE_PATH}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        spec.loader.exec_module(module)
        return module


class TestKeycloakSubValidation(unittest.TestCase):
    def _verify(self, claims: dict[str, object]):
        keycloak = _load_keycloak(claims)
        verifier = keycloak.KeycloakVerifier(
            issuer="https://idp.example/realms/main",
            audience="citadel",
            keys=_FakeKeySource(),
        )
        return verifier, keycloak.IdentityError

    def test_valid_sub_accepted(self) -> None:
        verifier, _ = self._verify(
            {"sub": "user-42", "tenant": "acme", "realm_access": {"roles": ["reader"]}}
        )
        principal = verifier.verify("fake-token")
        self.assertEqual(principal.user_id, "user-42")
        self.assertEqual(principal.tenant_id, "acme")
        self.assertEqual(principal.roles, frozenset({"reader"}))

    def test_invalid_sub_rejected(self) -> None:
        for bad_sub in (None, "", "   ", 123, ["user-42"], {"id": "user-42"}):
            with self.subTest(bad_sub=bad_sub):
                verifier, identity_error = self._verify(
                    {"sub": bad_sub, "tenant": "acme", "realm_access": {"roles": []}}
                )
                with self.assertRaises(identity_error):
                    verifier.verify("fake-token")


if __name__ == "__main__":
    unittest.main()
