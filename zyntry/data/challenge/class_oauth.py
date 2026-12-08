"""Class-based OAuth validator with issuer, audience, nbf and revocation checks.

The training token-auth family is a top-level function that only checks the
signature, expiry and issued-at claims.  This family wraps the same idea in a
service class with configuration, a clock, issuer/audience checks, nbf and a
revocation list.
"""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "class_oauth"
MODULE = "oauth_service.py"
BUGS = ("skip_audience", "skip_issuer", "skip_not_before", "skip_revocation")

BASE = '''\
import base64
import hashlib
import hmac
import json
import time


class InvalidToken(Exception):
    pass


def _b64d(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class OAuthValidator:
    """Validate HS256 access tokens for one issuer and one audience."""

    def __init__(self, secret, issuer, audience, revoked=None, clock=None):
        self.secret = secret
        self.issuer = issuer
        self.audience = audience
        self.revoked = set(revoked or ())
        self.clock = clock or (lambda: int(time.time()))

    def validate(self, token: str) -> dict:
        try:
            header_b64, payload_b64, signature = token.split(".")
            header = json.loads(_b64d(header_b64))
            payload = json.loads(_b64d(payload_b64))
        except Exception as exc:
            raise InvalidToken("malformed token") from exc
        if header.get("alg") != "HS256":
            raise InvalidToken("unsupported algorithm")
        expected = _b64e(
            hmac.new(
                self.secret.encode(),
                f"{header_b64}.{payload_b64}".encode(),
                hashlib.sha256,
            ).digest()
        )
        if not hmac.compare_digest(expected, signature):
            raise InvalidToken("bad signature")
        now = int(self.clock())
'''

CHECKS = {
    "skip_expiry": '''\
        if int(payload.get("exp", 0)) <= now:
            raise InvalidToken("expired")
''',
    "skip_future_iat": '''\
        if int(payload.get("iat", now)) > now:
            raise InvalidToken("issued in the future")
''',
    "skip_issuer": '''\
        if payload.get("iss") != self.issuer:
            raise InvalidToken("wrong issuer")
''',
    "skip_audience": '''\
        if payload.get("aud") != self.audience:
            raise InvalidToken("wrong audience")
''',
    "skip_not_before": '''\
        if int(payload.get("nbf", 0)) > now:
            raise InvalidToken("not yet valid")
''',
    "skip_revocation": '''\
        if payload.get("jti") in self.revoked:
            raise InvalidToken("revoked")
''',
}

TAIL = '''
        return payload
'''

TEST = '''\
import base64
import hashlib
import hmac
import json
import unittest

from oauth_service import InvalidToken, OAuthValidator

SECRET = "class-oauth-secret"
ISSUER = "https://issuer.example"
AUDIENCE = "billing-api"
NOW = 1800000000


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(header, payload):
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = b64e(hmac.new(SECRET.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


def valid_payload(**overrides):
    payload = {
        "sub": "user-1",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": NOW - 10,
        "nbf": NOW - 5,
        "exp": NOW + 3600,
        "jti": "token-1",
    }
    payload.update(overrides)
    return payload


VALID = make_token({"alg": "HS256", "typ": "JWT"}, valid_payload())


class SealedTests(unittest.TestCase):
    def setUp(self):
        self.validator = OAuthValidator(
            SECRET, ISSUER, AUDIENCE, revoked={"revoked-1"}, clock=lambda: NOW
        )

    def test_valid(self):
        self.assertEqual(self.validator.validate(VALID)["sub"], "user-1")

    def test_wrong_audience(self):
        token = make_token({"alg": "HS256"}, valid_payload(aud="admin-api"))
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)

    def test_wrong_issuer(self):
        token = make_token({"alg": "HS256"}, valid_payload(iss="https://evil.example"))
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)

    def test_not_yet_valid(self):
        token = make_token({"alg": "HS256"}, valid_payload(nbf=NOW + 60))
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)

    def test_revoked(self):
        token = make_token({"alg": "HS256"}, valid_payload(jti="revoked-1"))
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)

    def test_expired(self):
        token = make_token({"alg": "HS256"}, valid_payload(exp=NOW - 1))
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)

    def test_future_issued_at(self):
        token = make_token({"alg": "HS256"}, valid_payload(iat=NOW + 60))
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)

    def test_tampered(self):
        token = make_token({"alg": "HS256"}, valid_payload(sub="attacker"))
        parts = token.split(".")
        parts[1] = b64e(json.dumps(valid_payload(sub="admin"), separators=(",", ":")).encode())
        with self.assertRaises(InvalidToken):
            self.validator.validate(".".join(parts))

    def test_wrong_algorithm(self):
        token = make_token({"alg": "none"}, valid_payload())
        with self.assertRaises(InvalidToken):
            self.validator.validate(token)
'''


def source_for(bug: str | None) -> str:
    parts = [BASE]
    for name, block in CHECKS.items():
        if name != bug:
            parts.append(block)
    parts.append(TAIL)
    return "".join(parts)


def build_all() -> list[dict]:
    fixed = source_for(None)
    cases = []
    for index, bug in enumerate(BUGS):
        cases.append(
            make_case(
                subfamily=SUBFAMILY,
                seed=71000 + index,
                files={MODULE: source_for(bug)},
                reference_files={MODULE: fixed},
                tests={"test_sealed.py": TEST},
                bug=bug,
            )
        )
    return cases
