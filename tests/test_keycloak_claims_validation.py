from __future__ import annotations

import time
import unittest
from dataclasses import dataclass

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from citadel.identity.keycloak import IdentityError, KeycloakVerifier


@dataclass(frozen=True)
class _StaticKey:
    key: object


class _StaticKeys:
    def __init__(self, public_key: object) -> None:
        self._key = _StaticKey(public_key)

    def get_signing_key_from_jwt(self, token: str) -> _StaticKey:
        return self._key


ISSUER = "https://idp.example/realms/citadel"
AUDIENCE = "citadel-agent"


class TestKeycloakClaimsValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.verifier = KeycloakVerifier(ISSUER, AUDIENCE, _StaticKeys(cls.private_key.public_key()))

    def _mint(self, **overrides: object) -> str:
        now = int(time.time())
        claims: dict[str, object] = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 300,
            "sub": "user-123",
            "tenant": "tenant-a",
            "realm_access": {"roles": ["operator"]},
        }
        claims.update(overrides)
        return jwt.encode(claims, self.private_key, algorithm="RS256")

    def test_rejects_blank_or_whitespace_sub(self) -> None:
        for bad_sub in ("", "   "):
            with self.subTest(sub=bad_sub):
                with self.assertRaises(IdentityError):
                    self.verifier.verify(self._mint(sub=bad_sub))

    def test_ignores_non_string_and_blank_roles(self) -> None:
        token = self._mint(realm_access={"roles": ["operator", "", "   ", None, 42, {"bad": 1}]})
        principal = self.verifier.verify(token)
        self.assertEqual(principal.roles, frozenset({"operator"}))

    def test_accepts_valid_claims(self) -> None:
        principal = self.verifier.verify(self._mint(sub="user-123", tenant="tenant-a"))
        self.assertEqual(principal.user_id, "user-123")
        self.assertEqual(principal.tenant_id, "tenant-a")
        self.assertEqual(principal.roles, frozenset({"operator"}))


if __name__ == "__main__":
    unittest.main()
