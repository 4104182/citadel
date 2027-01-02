from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_run_token(claims: dict[str, object]) -> tuple[types.ModuleType, type[RuntimeError]]:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "identity" / "run_token.py"
    name = "_citadel_identity_run_token_scopes_test_mod"

    saved: dict[str, types.ModuleType | None] = {}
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
    for mod_name in names:
        saved[mod_name] = sys.modules.get(mod_name)

    try:
        mod_jwt = types.ModuleType("jwt")
        mod_jwt.PyJWTError = type("PyJWTError", (Exception,), {})
        mod_jwt.decode = lambda *args, **kwargs: claims
        mod_jwt.encode = lambda *args, **kwargs: "tok"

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


def _base_claims(**overrides: object) -> dict[str, object]:
    claims: dict[str, object] = {
        "iss": "citadel",
        "sub": "user-1",
        "tenant": "lab-a",
        "run_id": "run-1",
        "agent": "planner",
        "scopes": ["read"],
        "risk_tier": "T0",
        "aud": ["citadel.api"],
        "iat": 1,
        "exp": 9999999999,
    }
    claims.update(overrides)
    return claims


class TestIdentityRunTokenScopes(unittest.TestCase):
    def test_rejects_falsy_non_list_and_non_string_scope_entries(self) -> None:
        for bad in ("", 0, False, {}, ["read", 123], [None]):
            with self.subTest(bad=bad):
                mod, identity_error = _load_run_token(_base_claims(scopes=bad))
                with self.assertRaises(identity_error):
                    mod.verify_run_token("tok", object(), audience="citadel.api")

    def test_accepts_none_missing_and_string_list_scopes(self) -> None:
        for scopes_val, expected in (
            (None, frozenset()),
            ([], frozenset()),
            (["read", "write"], frozenset({"read", "write"})),
        ):
            with self.subTest(scopes=scopes_val):
                mod, _ = _load_run_token(_base_claims(scopes=scopes_val))
                ctx = mod.verify_run_token("tok", object(), audience="citadel.api")
                self.assertEqual(ctx.scopes, expected)


if __name__ == "__main__":
    unittest.main()
