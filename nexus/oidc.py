"""Offline-verifiable OIDC access tokens against an operator-pinned HTTPS JWKS.

No token-provided URL, issuer discovery, email matching, or automatic enrollment
is used. Key cache refresh failures fail closed after its bounded lifetime.
References: https://pyjwt.readthedocs.io/en/latest/api.html
"""
from __future__ import annotations

import json
import ssl
import threading
import time
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

import jwt


class IdentityError(ValueError):
    pass


def trusted_https_url(value):
    parsed = urlsplit(value or "")
    return bool(parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password and not parsed.fragment)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OIDCVerifier:
    def __init__(self, issuer, audience, jwks_url, required_scope="nexus:api", *, fetcher=None, clock=time.monotonic):
        if not trusted_https_url(issuer) or not trusted_https_url(jwks_url) or not audience or not required_scope:
            raise IdentityError("issuer, API audience, scope and trusted HTTPS JWKS URL are required")
        self.issuer, self.audience, self.jwks_url = issuer, audience, jwks_url
        self.required_scope = required_scope
        self._fetcher = fetcher or self._fetch
        self._clock = clock
        self._lock = threading.Lock()
        self._keys = {}
        self._expires_at = 0
        self._last_fetch = float("-inf")

    def _fetch(self):
        opener = build_opener(_NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))
        request = Request(self.jwks_url, headers={"Accept": "application/json"})
        with opener.open(request, timeout=3) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            raise IdentityError("JWKS response too large")
        return json.loads(raw)

    def _key(self, kid, algorithm):
        with self._lock:
            now = self._clock()
            cached = self._keys.get((kid, algorithm))
            if cached and now < self._expires_at:
                return cached
            # Bound unknown-kid refresh frequency, including failed requests.
            if now - self._last_fetch < 30:
                raise IdentityError("signing key unavailable")
            self._last_fetch = now
            try:
                document = self._fetcher()
                keys = document["keys"]
                if not isinstance(keys, list) or not 1 <= len(keys) <= 64:
                    raise IdentityError("invalid key set")
                parsed = {}
                for record in keys:
                    alg = record.get("alg")
                    if alg not in {"RS256", "ES256"} or record.get("use", "sig") != "sig":
                        continue
                    if record.get("key_ops") and "verify" not in record["key_ops"]:
                        continue
                    key_id = record.get("kid")
                    if not isinstance(key_id, str) or not 1 <= len(key_id) <= 128:
                        continue
                    key = jwt.PyJWK.from_dict(record, algorithm=alg)
                    if alg == "RS256" and (key.key_type != "RSA" or key.key.key_size < 2048):
                        continue
                    if alg == "ES256" and (key.key_type != "EC" or key.key.curve.name != "secp256r1"):
                        continue
                    if (key_id, alg) in parsed:
                        raise IdentityError("ambiguous key identifier")
                    parsed[(key_id, alg)] = key.key
                self._keys = parsed
                self._expires_at = now + 300
            except Exception as exc:
                raise IdentityError("signing key unavailable") from exc
            key = self._keys.get((kid, algorithm))
            if not key:
                raise IdentityError("signing key unavailable")
            return key

    def verify(self, token):
        if not isinstance(token, str) or not 1 <= len(token) <= 16384:
            raise IdentityError("invalid access token")
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            kid = header.get("kid")
            if algorithm not in {"RS256", "ES256"} or not isinstance(kid, str) or not 1 <= len(kid) <= 128:
                raise IdentityError("invalid token algorithm or key identifier")
            if header.get("typ", "JWT") not in {"JWT", "at+jwt"} or header.get("crit"):
                raise IdentityError("unsupported token header")
            key = self._key(kid, algorithm)
            claims = jwt.decode(token, key, algorithms=[algorithm], issuer=self.issuer, audience=self.audience,
                                options={"require": ["exp", "iss", "aud", "sub", "iat"], "verify_iat": True, "verify_nbf": True})
            if not isinstance(claims["sub"], str) or not 1 <= len(claims["sub"]) <= 512:
                raise IdentityError("invalid subject")
            for name in ("exp", "iat", "nbf"):
                if name in claims and (isinstance(claims[name], bool) or not isinstance(claims[name], (int, float))):
                    raise IdentityError("invalid token timestamp")
            if claims["exp"] <= claims["iat"] or claims["exp"] - claims["iat"] > 3600:
                raise IdentityError("access token lifetime exceeds one hour")
            scope = claims.get("scope", "")
            if not isinstance(scope, str) or self.required_scope not in scope.split():
                raise IdentityError("required API scope absent")
            if claims.get("token_use", "access") != "access":
                raise IdentityError("an access token is required")
            return claims
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, OverflowError) as exc:
            raise IdentityError("invalid access token") from exc
