"""Verify API access tokens from a configured OIDC identity provider."""

import hmac
import os
from functools import lru_cache
from urllib.parse import urlsplit

import jwt
from pydantic import ValidationError

from .domain import DEMO, Principal


def require_https(value: str) -> str:
    u = urlsplit(value)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.fragment or u.query:
        raise ValueError("Expected HTTPS endpoint")
    return value


class Verifier:
    def __init__(self, issuer: str, audience: str, jwks: str, secret: bytes):
        self.issuer = require_https(issuer)
        if not audience or len(secret) < 32:
            raise ValueError("Incomplete OIDC configuration")
        self.audience = audience
        self.keys = jwt.PyJWKClient(require_https(jwks), timeout=4)
        self.secret = secret

    def authenticate(self, token: str) -> Principal:
        if len(token) > 10_000:
            raise PermissionError
        try:
            if jwt.get_unverified_header(token).get("alg") != "RS256":
                raise PermissionError
            signing_key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "aud", "iss", "sub", "org", "roles"]},
            )
            roles = claims["roles"]
            if not isinstance(roles, list):
                raise PermissionError
            role = "ops" if "trace.ops" in roles else "qa" if "trace.qa" in roles else None
            if not role:
                raise PermissionError
            actor = hmac.new(self.secret, claims["sub"].encode(), "sha256").hexdigest()[:24]
            return Principal(tenant=claims["org"], role=role, actor=actor)
        except (jwt.PyJWTError, ValueError, TypeError, ValidationError) as exc:
            raise PermissionError from exc


@lru_cache(maxsize=1)
def verifier():
    return Verifier(
        os.environ["OIDC_ISSUER"],
        os.environ["OIDC_AUDIENCE"],
        os.environ["OIDC_JWKS"],
        os.environ["AUDIT_KEY"].encode(),
    )


def mode():
    name = os.getenv("TRACE_AUTH", "oidc")
    if name not in ("demo", "oidc"):
        raise RuntimeError("Unknown authentication mode")
    return name


def principal(header: str | None):
    if mode() == "demo":
        return DEMO
    if not header or not header.startswith("Bearer "):
        raise PermissionError
    return verifier().authenticate(header[7:])
