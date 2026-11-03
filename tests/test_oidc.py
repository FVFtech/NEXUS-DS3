"""Cryptographic OIDC verification without external network or IdP deployment."""
from __future__ import annotations

from http_transport import run_async
import json
import tempfile
import time
import unittest
from pathlib import Path
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa, ec

from nexus import api
from nexus.config import Settings
from nexus.db import Database
from nexus.oidc import OIDCVerifier, IdentityError
from nexus.workflow import WorkflowService


class OIDCTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.issuer = "https://identity.example.test/"
        self.audience = "https://nexus.example.test/api"
        self.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        self.jwk.update({"kid": "key-1", "alg": "RS256", "use": "sig"})
        self.fetches = 0
        self.now = 1000.0
        self.verifier = OIDCVerifier(self.issuer, self.audience, self.issuer + "keys", fetcher=self.fetch, clock=lambda: self.now)

    def fetch(self):
        self.fetches += 1
        return {"keys": [self.jwk]}

    def token(self, changes=None, key=None, headers=None):
        now = int(time.time())
        claims = {"iss": self.issuer, "aud": self.audience, "sub": "subject-123", "iat": now - 1, "exp": now + 300, "scope": "nexus:api"}
        claims.update(changes or {})
        return jwt.encode(claims, key or self.key, algorithm="RS256", headers={"kid": "key-1", "typ": "at+jwt", **(headers or {})})

    def test_valid_rsa_token_and_bounded_key_cache(self):
        token = self.token()
        self.assertEqual(self.verifier.verify(token)["sub"], "subject-123")
        self.verifier.verify(token)
        self.assertEqual(self.fetches, 1)
        self.now += 301
        self.verifier.verify(token)
        self.assertEqual(self.fetches, 2)

    def test_invalid_claims_and_signature_rejected(self):
        now = int(time.time())
        cases = [{"iss": "https://attacker.example/"}, {"aud": "wrong-api"}, {"exp": now - 1}, {"scope": "openid profile"}, {"sub": ""}, {"iat": now + 60}, {"nbf": now + 60}, {"exp": now + 7200}, {"token_use": "id"}]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(IdentityError):
                self.verifier.verify(self.token(changes))
        with self.assertRaises(IdentityError):
            self.verifier.verify(self.token(key=self.other_key))
        claims = {"iss": self.issuer, "aud": self.audience, "sub": "subject-123", "exp": now + 300, "scope": "nexus:api"}
        with self.assertRaises(IdentityError):
            self.verifier.verify(jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "key-1"}))

    def test_none_and_hmac_algorithms_rejected_before_network(self):
        now = int(time.time())
        claims = {"sub": "subject-123", "iat": now, "exp": now + 100}
        for algorithm, key in [("none", None), ("HS256", "a" * 32)]:
            with self.subTest(algorithm=algorithm), self.assertRaises(IdentityError):
                self.verifier.verify(jwt.encode(claims, key, algorithm=algorithm, headers={"kid": "key-1"}))
        self.assertEqual(self.fetches, 0)

    def test_unknown_kid_refresh_is_rate_limited_and_rotation_supported(self):
        self.verifier.verify(self.token())
        unknown = self.token(headers={"kid": "key-2"})
        with self.assertRaises(IdentityError):
            self.verifier.verify(unknown)
        self.assertEqual(self.fetches, 1)
        self.now += 31
        self.jwk["kid"] = "key-2"
        self.assertEqual(self.verifier.verify(unknown)["sub"], "subject-123")
        self.assertEqual(self.fetches, 2)

    def test_expired_cache_fails_closed_when_jwks_unavailable(self):
        token = self.token()
        self.verifier.verify(token)
        self.now += 301
        def unavailable():
            raise OSError("network outage")
        self.verifier._fetcher = unavailable
        with self.assertRaises(IdentityError):
            self.verifier.verify(token)

    def test_https_pinned_endpoints_required(self):
        for issuer, url in [("http://identity/", "https://identity/keys"), (self.issuer, "http://identity/keys"), (self.issuer, "https://user:password@identity/keys")]:
            with self.subTest(issuer=issuer, url=url), self.assertRaises(IdentityError):
                OIDCVerifier(issuer, self.audience, url)

    def test_ec_token(self):
        key = ec.generate_private_key(ec.SECP256R1())
        record = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
        record.update({"kid": "ec-1", "alg": "ES256"})
        verifier = OIDCVerifier(self.issuer, self.audience, self.issuer + "keys", fetcher=lambda: {"keys": [record]})
        now = int(time.time())
        token = jwt.encode({"iss": self.issuer, "aud": self.audience, "sub": "ec-sub", "iat": now - 1, "exp": now + 100, "scope": "nexus:api"}, key, algorithm="ES256", headers={"kid": "ec-1"})
        self.assertEqual(verifier.verify(token)["sub"], "ec-sub")

    def test_explicit_subject_binding_no_email_mapping_and_user_disable(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(Path(directory) / "test.sqlite3", "key", "a@example.test", "password", openid_issuer=self.issuer, openid_audience=self.audience, openid_jwks_url=self.issuer + "keys")
            database = Database(settings)
            service = WorkflowService(database, settings)
            ids = service.seed_demo()
            previous = api.settings, api.db, api.svc, api._oidc_config, api._oidc_verifier
            api.settings, api.db, api.svc = settings, database, service
            api._oidc_config = (settings.openid_issuer, settings.openid_audience, settings.openid_jwks_url, settings.openid_required_scope)
            api._oidc_verifier = self.verifier
            from nexus.web import app
            async def invoke(token):
                messages = []
                async def receive(): return {"type": "http.request", "body": b""}
                async def send(message): messages.append(message)
                await app({"type": "http", "path": "/dashboard", "method": "GET", "query_string": b"", "headers": [(b"authorization", ("Bearer " + token).encode())]}, receive, send)
                return messages[0]["status"]
            try:
                token = self.token({"email": settings.bootstrap_email})
                self.assertEqual(run_async(invoke(token)), 401)
                with database.transaction() as conn:
                    conn.execute("INSERT INTO oidc_identities (identity_id,issuer,subject,user_id) VALUES (?,?,?,?)", (str(uuid4()), self.issuer, "subject-123", ids["operator_id"]))
                self.assertEqual(run_async(invoke(token)), 200)
                with database.transaction() as conn:
                    conn.execute("UPDATE users SET status='DISABLED' WHERE user_id=?", (ids["operator_id"],))
                self.assertEqual(run_async(invoke(token)), 401)
            finally:
                api.settings, api.db, api.svc, api._oidc_config, api._oidc_verifier = previous


if __name__ == "__main__":
    unittest.main()
