"""DPoP proof verification bound to an access token."""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "dpop_binding"
MODULE = "dpop.py"
BUGS = (
    "no_typ_check",
    "no_signature",
    "no_htm",
    "no_htu",
    "no_iat",
    "no_replay",
    "no_ath",
    "no_cnf",
)

BASE = '''\
import base64
import hashlib
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def _b64d(part):
    pad = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + pad)


def _b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _thumbprint(jwk):
    canonical = json.dumps(
        {"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"]},
        separators=(",", ":"),
        sort_keys=True,
    )
    return _b64e(hashlib.sha256(canonical.encode()).digest())


def verify_dpop(proof, access_token, method, url, now, seen_jti):
    try:
        header_b64, payload_b64, signature_b64 = proof.split(".")
        header = json.loads(_b64d(header_b64))
        payload = json.loads(_b64d(payload_b64))
        signature = _b64d(signature_b64)
    except Exception:
        return False
'''

CHECKS = (
    (
        "no_typ_check",
        '''\
    if header.get("typ") != "dpop+jwt" or header.get("alg") != "EdDSA":
        return False
''',
    ),
    (
        "no_signature",
        '''\
    jwk = header.get("jwk")
    if not isinstance(jwk, dict):
        return False
    try:
        public_key = Ed25519PublicKey.from_public_bytes(_b64d(jwk["x"]))
        public_key.verify(signature, f"{header_b64}.{payload_b64}".encode())
    except Exception:
        return False
''',
    ),
    (
        "no_htm",
        '''\
    if payload.get("htm") != method:
        return False
''',
    ),
    (
        "no_htu",
        '''\
    if payload.get("htu") != url:
        return False
''',
    ),
    (
        "no_iat",
        '''\
    if abs(now - int(payload.get("iat", 0))) > 300:
        return False
''',
    ),
    (
        "no_replay",
        '''\
    jti = payload.get("jti")
    if not jti or jti in seen_jti:
        return False
    seen_jti.add(jti)
''',
    ),
    (
        "no_ath",
        '''\
    expected_ath = _b64e(hashlib.sha256(access_token.encode()).digest())
    if payload.get("ath") != expected_ath:
        return False
''',
    ),
    (
        "no_cnf",
        '''\
    try:
        _, at_payload_b64, _ = access_token.split(".")
        at_payload = json.loads(_b64d(at_payload_b64))
        bound = at_payload.get("cnf", {}).get("jkt")
        jwk = header.get("jwk") or {}
        proof_jkt = _thumbprint(jwk)
    except Exception:
        return False
    if bound != proof_jkt:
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

from __STEM__ import verify_dpop

SEED = "__SEED__"
NOW = 1800000000
URL = "https://api.example/resource"
CLIENT = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("client:" + SEED).encode()).digest())
OTHER = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("other:" + SEED).encode()).digest())
AS = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("as:" + SEED).encode()).digest())


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64d(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def jwk(key):
    raw = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return {"kty": "OKP", "crv": "Ed25519", "x": b64e(raw)}


def thumbprint(value):
    canonical = json.dumps(value, separators=(",", ":"), sort_keys=True)
    return b64e(hashlib.sha256(canonical.encode()).digest())


def access_token(jkt, sub="u1", key=AS):
    header = {"alg": "EdDSA", "typ": "at+jwt", "kid": "as1"}
    payload = {"sub": sub, "cnf": {"jkt": jkt}}
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(payload, separators=(",", ":")).encode())
    return f"{h}.{p}.{b64e(key.sign(f'{h}.{p}'.encode()))}"


def make_proof(access, method="POST", url=URL, iat=NOW, jti="p1", key=CLIENT, header_jwk=None, header=None):
    if header is None:
        header = {"alg": "EdDSA", "typ": "dpop+jwt", "jwk": header_jwk or jwk(key)}
    payload = {
        "htm": method,
        "htu": url,
        "iat": iat,
        "jti": jti,
        "ath": b64e(hashlib.sha256(access.encode()).digest()),
    }
    h = b64e(json.dumps(header, separators=(",", ":")).encode())
    p = b64e(json.dumps(payload, separators=(",", ":")).encode())
    return f"{h}.{p}.{b64e(key.sign(f'{h}.{p}'.encode()))}"


CLIENT_JKT = thumbprint(jwk(CLIENT))
OTHER_JKT = thumbprint(jwk(OTHER))
TOKEN = access_token(CLIENT_JKT)
OTHER_TOKEN = access_token(CLIENT_JKT, sub="u2")
OTHER_BOUND = access_token(OTHER_JKT)
PROOF = make_proof(TOKEN)


class SealedTests(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(verify_dpop(PROOF, TOKEN, "POST", URL, NOW, set()))

    def test_wrong_method(self):
        proof = make_proof(TOKEN, method="GET")
        self.assertFalse(verify_dpop(proof, TOKEN, "POST", URL, NOW, set()))

    def test_wrong_url(self):
        proof = make_proof(TOKEN, url="https://evil.example/resource")
        self.assertFalse(verify_dpop(proof, TOKEN, "POST", URL, NOW, set()))

    def test_replay(self):
        seen = set()
        self.assertTrue(verify_dpop(PROOF, TOKEN, "POST", URL, NOW, seen))
        self.assertFalse(verify_dpop(PROOF, TOKEN, "POST", URL, NOW, seen))

    def test_wrong_ath(self):
        proof = make_proof(OTHER_TOKEN, jti="p2")
        self.assertFalse(verify_dpop(proof, TOKEN, "POST", URL, NOW, set()))

    def test_wrong_cnf(self):
        proof = make_proof(OTHER_BOUND, jti="p3")
        self.assertFalse(verify_dpop(proof, OTHER_BOUND, "POST", URL, NOW, set()))

    def test_stale_iat(self):
        proof = make_proof(TOKEN, iat=NOW - 1000)
        self.assertFalse(verify_dpop(proof, TOKEN, "POST", URL, NOW, set()))

    def test_tampered_proof(self):
        proof = make_proof(TOKEN, key=OTHER, header_jwk=jwk(CLIENT))
        self.assertFalse(verify_dpop(proof, TOKEN, "POST", URL, NOW, set()))

    def test_wrong_typ(self):
        proof = make_proof(TOKEN, header={"alg": "EdDSA", "typ": "jwt", "jwk": jwk(CLIENT)})
        self.assertFalse(verify_dpop(proof, TOKEN, "POST", URL, NOW, set()))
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
