"""OAuth access-token validation: claims, signature and revocation."""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "oauth_validation"
MODULE = "oauth.py"
BUGS = (
    "accept_any_alg",
    "skip_signature",
    "skip_issuer",
    "skip_audience",
    "skip_expiry",
    "skip_not_before",
    "skip_revocation",
)

BASE = '''\
import base64
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def _b64d(part):
    pad = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + pad)


def verify_access_token(token, jwks, issuer, audience, now, revoked=None):
    revoked = revoked or set()
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64d(header_b64))
        payload = json.loads(_b64d(payload_b64))
        signature = _b64d(signature_b64)
    except Exception:
        return False
'''

CHECKS = (
    (
        "accept_any_alg",
        '''\
    if header.get("alg") != "EdDSA":
        return False
''',
    ),
    (
        "skip_signature",
        '''\
    kid = header.get("kid")
    key = None
    for candidate in jwks.get("keys", []):
        if candidate.get("kid") == kid:
            key = candidate
            break
    if key is None:
        return False
    try:
        public_key = Ed25519PublicKey.from_public_bytes(_b64d(key["x"]))
        public_key.verify(signature, f"{header_b64}.{payload_b64}".encode())
    except Exception:
        return False
''',
    ),
    (
        "skip_issuer",
        '''\
    if payload.get("iss") != issuer:
        return False
''',
    ),
    (
        "skip_audience",
        '''\
    aud = payload.get("aud")
    if isinstance(aud, list):
        if audience not in aud:
            return False
    elif aud != audience:
        return False
''',
    ),
    (
        "skip_expiry",
        '''\
    exp = payload.get("exp")
    if exp is None or int(exp) <= now:
        return False
''',
    ),
    (
        "skip_not_before",
        '''\
    nbf = payload.get("nbf")
    if nbf is not None and int(nbf) > now:
        return False
''',
    ),
    (
        "skip_revocation",
        '''\
    if payload.get("jti") in revoked:
        return False
''',
    ),
)

TAIL = '''
    return True
'''

TEST_TEMPLATE = '''\
import base64
import hashlib
import json
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from __STEM__ import verify_access_token

SEED = "__SEED__"
ISSUER = "https://issuer.example"
AUDIENCE = "halo-api"
NOW = 1800000000
KID = "k1"

PRIVATE = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("key:" + SEED).encode()).digest())
PUBLIC = PRIVATE.public_key()
OTHER = Ed25519PrivateKey.generate()
RAW = PUBLIC.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64d(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def public_jwk():
    return {"kty": "OKP", "crv": "Ed25519", "x": b64e(RAW), "kid": KID}


def make_token(header, payload, key=PRIVATE):
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(payload, separators=(",", ":")).encode())
    signature = key.sign(f"{h}.{p}".encode())
    return f"{h}.{p}.{b64e(signature)}"


JWKS = {"keys": [public_jwk()]}
BASE_PAYLOAD = {
    "iss": ISSUER,
    "aud": AUDIENCE,
    "sub": "u1",
    "iat": NOW - 10,
    "nbf": NOW - 10,
    "exp": NOW + 3600,
    "jti": "j1",
}
HEADER = {"alg": "EdDSA", "typ": "JWT", "kid": KID}
VALID = make_token(HEADER, BASE_PAYLOAD)


class SealedTests(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(verify_access_token(VALID, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_tampered_signature(self):
        token = make_token(HEADER, BASE_PAYLOAD, key=OTHER)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_alg_none_rejected(self):
        token = make_token({"alg": "none", "typ": "JWT", "kid": KID}, BASE_PAYLOAD)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_wrong_issuer(self):
        payload = dict(BASE_PAYLOAD, iss="https://evil.example")
        token = make_token(HEADER, payload)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_wrong_audience(self):
        payload = dict(BASE_PAYLOAD, aud="other-api")
        token = make_token(HEADER, payload)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_expired(self):
        payload = dict(BASE_PAYLOAD, exp=NOW - 1)
        token = make_token(HEADER, payload)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_future_not_before(self):
        payload = dict(BASE_PAYLOAD, nbf=NOW + 3600)
        token = make_token(HEADER, payload)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_revoked(self):
        self.assertFalse(verify_access_token(VALID, JWKS, ISSUER, AUDIENCE, NOW, {"j1"}))

    def test_unknown_kid(self):
        token = make_token({"alg": "EdDSA", "typ": "JWT", "kid": "k2"}, BASE_PAYLOAD)
        self.assertFalse(verify_access_token(token, JWKS, ISSUER, AUDIENCE, NOW, set()))

    def test_malformed(self):
        self.assertFalse(verify_access_token("not-a-token", JWKS, ISSUER, AUDIENCE, NOW, set()))
'''


def source_for(bug: str | None) -> str:
    parts = [BASE]
    for name, block in CHECKS:
        if name != bug:
            parts.append(block)
    parts.append(TAIL)
    return "".join(parts)


def build(seed: int) -> dict:
    bug = BUGS[seed % len(BUGS)]
    fixed = source_for(None)
    buggy = source_for(bug)
    tests = {
        "test_sealed.py": TEST_TEMPLATE.replace("__STEM__", MODULE[:-3]).replace(
            "__SEED__", str(seed)
        )
    }
    return make_case(
        subfamily=SUBFAMILY,
        seed=seed,
        module=MODULE,
        buggy=buggy,
        fixed=fixed,
        tests=tests,
        bug=bug,
    )
