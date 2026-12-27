import secrets
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from tracepilot.auth import Verifier, principal, require_https
from tracepilot.domain import DEMO

ISSUER = "https://issuer.example.invalid"


@pytest.fixture(scope="module")
def auth():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = Verifier(ISSUER, "qa", ISSUER + "/keys", secrets.token_bytes(32))
    verifier.keys.get_signing_key_from_jwt = lambda _: SimpleNamespace(key=key.public_key())

    def mint(**kwargs):
        now = int(time.time())
        values = {
            "iss": ISSUER,
            "aud": "qa",
            "sub": "subject-004",
            "roles": ["trace.qa"],
            "org": "plant",
            "iat": now,
            "exp": now + 120,
        }
        return jwt.encode({**values, **kwargs}, key, algorithm="RS256")

    return verifier, mint


@pytest.mark.parametrize(
    "claim",
    [
        {"iss": "https://other.invalid"},
        {"exp": 0},
        {"aud": "wrong"},
        {"roles": []},
        {"org": "bad:input"},
        {"roles": "trace.ops"},
        {"roles": ["read"]},
        {"iat": 4102444800},
    ],
)
def test_reject_bad_claims(auth, claim):
    verifier, mint = auth
    with pytest.raises(PermissionError):
        verifier.authenticate(mint(**claim))


def test_authorized_role(auth):
    verifier, mint = auth
    qa = verifier.authenticate(mint())
    ops = verifier.authenticate(mint(roles=["trace.ops"]))
    assert qa.grants == ["qa"] and ops.grants == ["qa", "ops"]
    assert qa.actor == ops.actor and qa.actor != "subject-004"


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://example.invalid",
        "ftp://example.invalid",
        "https://user@example.invalid",
        "https://example.invalid?q=1",
    ],
)
def test_require_tls(endpoint):
    with pytest.raises(ValueError):
        require_https(endpoint)


def test_no_implicit_login(monkeypatch):
    monkeypatch.delenv("TRACE_AUTH", raising=False)
    with pytest.raises(PermissionError):
        principal(None)
    monkeypatch.setenv("TRACE_AUTH", "demo")
    assert principal("Bearer arbitrary") == DEMO


def test_reject_unknown_mode(monkeypatch):
    monkeypatch.setenv("TRACE_AUTH", "other")
    with pytest.raises(RuntimeError):
        principal(None)
