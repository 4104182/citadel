from __future__ import annotations

import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from citadel.identity.keycloak import IdentityError, Principal
from citadel.identity.run_token import API_AUDIENCE, mint_run_token, verify_run_token


class TestMintRunTokenValidation(unittest.TestCase):
    def setUp(self) -> None:
        self.key = Ed25519PrivateKey.generate()

    def test_rejects_whitespace_only_tenant(self) -> None:
        principal = Principal(user_id="u1", tenant_id="   ", roles=frozenset())
        with self.assertRaises(IdentityError):
            mint_run_token(
                principal,
                agent_id="docker",
                scopes=frozenset(),
                risk_tier="T0",
                private_key=self.key,
            )

    def test_rejects_nonpositive_and_bool_ttl(self) -> None:
        principal = Principal(user_id="u1", tenant_id="t1", roles=frozenset())
        for bad_ttl in (0, -60, True, False):
            with self.assertRaises(IdentityError):
                mint_run_token(
                    principal,
                    agent_id="docker",
                    scopes=frozenset(),
                    risk_tier="T0",
                    private_key=self.key,
                    ttl_seconds=bad_ttl,  # type: ignore[arg-type]
                )

    def test_accepts_valid_tenant_and_positive_ttl(self) -> None:
        principal = Principal(user_id="u1", tenant_id="t1", roles=frozenset())
        token, ctx = mint_run_token(
            principal,
            agent_id="docker",
            scopes=frozenset({"read"}),
            risk_tier="T0",
            private_key=self.key,
            ttl_seconds=120,
        )
        verified = verify_run_token(token, self.key.public_key(), audience=API_AUDIENCE)
        self.assertEqual(verified, ctx)


if __name__ == "__main__":
    unittest.main()
