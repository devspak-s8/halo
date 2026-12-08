"""ES256 JWKS verification with key rotation and retired-key rejection.

The training JWKS case uses Ed25519 and raw public bytes.  This family uses
P-256 EC keys, a JWK document with x/y coordinates, raw JWT R||S signatures,
and a refresh-on-unknown-kid policy.
"""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "ecdsa_jwks"
MODULE = "ecdsa_jwks.py"
BUGS = ("skip_alg", "skip_refresh", "skip_active", "skip_signature")

BASE = '''\
import base64
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils


class InvalidToken(Exception):
    pass


def _b64d(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


class JwksVerifier:
    def __init__(self, fetch, active_kids=None):
        self.fetch = fetch
        self.active_kids = set(active_kids or ())
        self.keys = {}
        self.refresh()

    def refresh(self):
        document = self.fetch()
        self.keys = {item["kid"]: item for item in document.get("keys", [])}

    def _public_key(self, jwk):
        if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
            raise InvalidToken("unsupported key")
        point = b"\\x04" + _b64d(jwk["x"]) + _b64d(jwk["y"])
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)

    def verify(self, token: str, now: int) -> dict:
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
        if header.get("alg") != "ES256":
            raise InvalidToken("unsupported algorithm")
''',
    "skip_refresh": '''\
        kid = header.get("kid")
        if kid not in self.keys:
            self.refresh()
''',
    "skip_active": '''\
        if kid not in self.active_kids:
            raise InvalidToken("retired key")
''',
    "skip_signature": '''\
        key = self.keys.get(kid)
        if key is None:
            raise InvalidToken("unknown key")
        if len(signature) != 64:
            raise InvalidToken("bad signature length")
        r = int.from_bytes(signature[:32], "big")
        s = int.from_bytes(signature[32:], "big")
        der = utils.encode_dss_signature(r, s)
        try:
            self._public_key(key).verify(
                der,
                f"{header_b64}.{payload_b64}".encode(),
                ec.ECDSA(hashes.SHA256()),
            )
        except InvalidSignature as exc:
            raise InvalidToken("bad signature") from exc
''',
}

TAIL = '''\
        if int(payload.get("exp", 0)) <= now:
            raise InvalidToken("expired")
        return payload
'''

TEST = '''\
import base64
import json
import unittest

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

from ecdsa_jwks import InvalidToken, JwksVerifier

NOW = 1800000000
K1 = ec.generate_private_key(ec.SECP256R1())
K2 = ec.generate_private_key(ec.SECP256R1())
OTHER = ec.generate_private_key(ec.SECP256R1())
STATE = {"doc": {"keys": []}}


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def public_jwk(kid, key):
    numbers = key.public_key().public_numbers()
    return {
        "kty": "EC",
        "crv": "P-256",
        "kid": kid,
        "x": b64e(numbers.x.to_bytes(32, "big")),
        "y": b64e(numbers.y.to_bytes(32, "big")),
    }


def fetch():
    return STATE["doc"]


def make_token(kid, key, payload=None, alg="ES256"):
    if payload is None:
        payload = {"sub": "u1", "exp": NOW + 3600}
    header = {"alg": alg, "typ": "JWT", "kid": kid}
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(payload, separators=(",", ":")).encode())
    der = key.sign(f"{h}.{p}".encode(), ec.ECDSA(hashes.SHA256()))
    r, s = utils.decode_dss_signature(der)
    raw = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"{h}.{p}.{b64e(raw)}"


TOKEN1 = make_token("k1", K1)
TOKEN2 = make_token("k2", K2)
EXPIRED = make_token("k1", K1, payload={"sub": "u1", "exp": NOW - 1})
TAMPERED = make_token("k1", OTHER)
WRONG_ALG = make_token("k1", K1, alg="RS256")
UNKNOWN = make_token("k9", K1)


class SealedTests(unittest.TestCase):
    def setUp(self):
        STATE["doc"] = {"keys": [public_jwk("k1", K1)]}
        self.store = JwksVerifier(fetch, active_kids={"k1"})

    def test_current_key(self):
        self.assertEqual(self.store.verify(TOKEN1, NOW)["sub"], "u1")

    def test_rotated_key_after_refresh(self):
        STATE["doc"] = {"keys": [public_jwk("k1", K1), public_jwk("k2", K2)]}
        self.store.active_kids = {"k2"}
        self.assertEqual(self.store.verify(TOKEN2, NOW)["sub"], "u1")

    def test_retired_key_rejected(self):
        STATE["doc"] = {"keys": [public_jwk("k1", K1), public_jwk("k2", K2)]}
        self.store.active_kids = {"k2"}
        self.store.refresh()
        with self.assertRaises(InvalidToken):
            self.store.verify(TOKEN1, NOW)

    def test_expired_rejected(self):
        with self.assertRaises(InvalidToken):
            self.store.verify(EXPIRED, NOW)

    def test_tampered_rejected(self):
        with self.assertRaises(InvalidToken):
            self.store.verify(TAMPERED, NOW)

    def test_wrong_algorithm_rejected(self):
        with self.assertRaises(InvalidToken):
            self.store.verify(WRONG_ALG, NOW)

    def test_unknown_kid_rejected(self):
        with self.assertRaises(InvalidToken):
            self.store.verify(UNKNOWN, NOW)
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
                seed=71200 + index,
                files={MODULE: source_for(bug)},
                reference_files={MODULE: fixed},
                tests={"test_sealed.py": TEST},
                bug=bug,
            )
        )
    return cases
