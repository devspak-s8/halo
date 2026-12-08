"""RS256 JWT verification with ``cryptography`` rather than a JWT library.

The training set uses HMAC-SHA256 tokens and a small amount of Ed25519 for
DPoP.  This family requires the model to verify RSA PKCS#1 v1.5 signatures
directly and to enforce the audience claim.
"""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "rsa_jwt"
MODULE = "rsa_tokens.py"
BUGS = ("skip_alg", "skip_signature", "skip_expiry", "skip_audience")

BASE = '''\
import base64
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding


class InvalidToken(Exception):
    pass


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64d(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def issue(private_key, claims: dict, kid: str = "rsa-1") -> str:
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    header_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64e(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header_b64}.{payload_b64}.{_b64e(signature)}"


def verify(public_key, token: str, now: int, audience: str | None = None) -> dict:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64d(header_b64))
        payload = json.loads(_b64d(payload_b64))
        signature = _b64d(signature_b64)
    except Exception as exc:
        raise InvalidToken("malformed token") from exc
'''

CHECKS = {
    "skip_alg": '''\
    if header.get("alg") != "RS256":
        raise InvalidToken("unsupported algorithm")
''',
    "skip_signature": '''\
    try:
        public_key.verify(
            signature,
            f"{header_b64}.{payload_b64}".encode(),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except InvalidSignature as exc:
        raise InvalidToken("bad signature") from exc
''',
    "skip_expiry": '''\
    if int(payload.get("exp", 0)) <= now:
        raise InvalidToken("expired")
''',
    "skip_audience": '''\
    if audience is not None and payload.get("aud") != audience:
        raise InvalidToken("wrong audience")
''',
}

TAIL = '''
    return payload
'''

TEST = '''\
import base64
import json
import unittest

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from rsa_tokens import InvalidToken, issue, verify

NOW = 1800000000
AUDIENCE = "orders-api"
PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC = PRIVATE.public_key()
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(private_key, claims, alg="RS256"):
    header = {"alg": alg, "typ": "JWT", "kid": "rsa-1"}
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(claims, separators=(",", ":")).encode())
    sig = private_key.sign(f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{h}.{p}.{b64e(sig)}"


def claims(**overrides):
    payload = {
        "sub": "user-1",
        "aud": AUDIENCE,
        "iat": NOW - 10,
        "exp": NOW + 3600,
    }
    payload.update(overrides)
    return payload


VALID = issue(PRIVATE, claims())


class SealedTests(unittest.TestCase):
    def test_valid(self):
        payload = verify(PUBLIC, VALID, NOW, audience=AUDIENCE)
        self.assertEqual(payload["sub"], "user-1")

    def test_wrong_audience(self):
        token = issue(PRIVATE, claims(aud="admin-api"))
        with self.assertRaises(InvalidToken):
            verify(PUBLIC, token, NOW, audience=AUDIENCE)

    def test_expired(self):
        token = issue(PRIVATE, claims(exp=NOW - 1))
        with self.assertRaises(InvalidToken):
            verify(PUBLIC, token, NOW, audience=AUDIENCE)

    def test_tampered_payload(self):
        header_b64, payload_b64, signature = VALID.split(".")
        forged = b64e(json.dumps(claims(sub="admin"), separators=(",", ":")).encode())
        with self.assertRaises(InvalidToken):
            verify(PUBLIC, f"{header_b64}.{forged}.{signature}", NOW, audience=AUDIENCE)

    def test_wrong_key(self):
        token = make_token(OTHER, claims())
        with self.assertRaises(InvalidToken):
            verify(PUBLIC, token, NOW, audience=AUDIENCE)

    def test_wrong_algorithm(self):
        token = make_token(PRIVATE, claims(), alg="RS512")
        with self.assertRaises(InvalidToken):
            verify(PUBLIC, token, NOW, audience=AUDIENCE)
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
                seed=71100 + index,
                files={MODULE: source_for(bug)},
                reference_files={MODULE: fixed},
                tests={"test_sealed.py": TEST},
                bug=bug,
            )
        )
    return cases
