"""JWKS rotation: refresh on unknown kid, retire old keys, enforce expiry."""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "jwks_rotation"
MODULE = "jwks.py"
BUGS = (
    "no_alg_check",
    "no_refresh",
    "no_active_check",
    "no_signature",
    "no_expiry",
)

BASE = '''\
import base64
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def _b64d(part):
    pad = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + pad)


class KeyStore:
    def __init__(self, fetch, active_kids=None):
        self.fetch = fetch
        self.active_kids = set(active_kids or [])
        self.keys = {}
        self.refresh()

    def refresh(self):
        document = self.fetch()
        self.keys = {item["kid"]: item for item in document.get("keys", [])}

    def verify(self, token, now):
        try:
            header_b64, payload_b64, signature_b64 = token.split(".")
            header = json.loads(_b64d(header_b64))
            payload = json.loads(_b64d(payload_b64))
            signature = _b64d(signature_b64)
        except Exception:
            return False
        kid = header.get("kid")
'''

CHECKS = (
    (
        "no_alg_check",
        '''\
        if header.get("alg") != "EdDSA":
            return False
''',
    ),
    (
        "no_refresh",
        '''\
        if kid not in self.keys:
            self.refresh()
''',
    ),
    (
        "no_active_check",
        '''\
        if kid not in self.active_kids:
            return False
''',
    ),
    (
        "no_signature",
        '''\
        key = self.keys.get(kid)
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
        "no_expiry",
        '''\
        if int(payload.get("exp", 0)) <= now:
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

from __STEM__ import KeyStore

SEED = "__SEED__"
NOW = 1800000000
K1 = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("k1:" + SEED).encode()).digest())
K2 = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("k2:" + SEED).encode()).digest())
OTHER = Ed25519PrivateKey.generate()
STATE = {"doc": {"keys": []}}


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def public_jwk(kid, key):
    raw = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return {"kty": "OKP", "crv": "Ed25519", "x": b64e(raw), "kid": kid}


def fetch():
    return STATE["doc"]


def make_token(kid, key, payload=None, header=None):
    if payload is None:
        payload = {"iss": "https://issuer.example", "sub": "u1", "exp": NOW + 3600}
    if header is None:
        header = {"alg": "EdDSA", "typ": "JWT", "kid": kid}
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(payload, separators=(",", ":")).encode())
    signature = key.sign(f"{h}.{p}".encode())
    return f"{h}.{p}.{b64e(signature)}"


TOKEN1 = make_token("k1", K1)
TOKEN2 = make_token("k2", K2)
EXPIRED = make_token("k1", K1, payload={"sub": "u1", "exp": NOW - 1})
TAMPERED = make_token("k1", OTHER)
ALG_NONE = make_token("k1", K1, header={"alg": "none", "typ": "JWT", "kid": "k1"})


class SealedTests(unittest.TestCase):
    def setUp(self):
        STATE["doc"] = {"keys": [public_jwk("k1", K1)]}
        self.store = KeyStore(fetch, active_kids={"k1"})

    def test_current_key(self):
        self.assertTrue(self.store.verify(TOKEN1, NOW))

    def test_rotated_key_after_refresh(self):
        STATE["doc"] = {"keys": [public_jwk("k1", K1), public_jwk("k2", K2)]}
        self.store.active_kids = {"k2"}
        self.assertTrue(self.store.verify(TOKEN2, NOW))

    def test_retired_key_rejected(self):
        STATE["doc"] = {"keys": [public_jwk("k1", K1), public_jwk("k2", K2)]}
        self.store.active_kids = {"k2"}
        self.store.refresh()
        self.assertFalse(self.store.verify(TOKEN1, NOW))

    def test_expired_rejected(self):
        self.assertFalse(self.store.verify(EXPIRED, NOW))

    def test_tampered_rejected(self):
        self.assertFalse(self.store.verify(TAMPERED, NOW))

    def test_alg_none_rejected(self):
        self.assertFalse(self.store.verify(ALG_NONE, NOW))

    def test_unknown_kid_rejected(self):
        self.assertFalse(self.store.verify(make_token("k9", K1), NOW))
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
