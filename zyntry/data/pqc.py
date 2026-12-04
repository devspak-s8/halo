"""Post-quantum migration cases for the Zyntry fixer.

Four sub-families, each a small Python service that signs, encrypts or stores
keys with RSA or ECDSA. The sealed tests fail the legacy primitive and pass
only after a migration to ML-DSA-65 or ML-KEM-768, using the real
``cryptography`` package already in the Halo image.

The model never sees the sealed test source. It sees the broken artifact and
the failing test output, and returns the corrected file.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import random

from zyntry.common import SYSTEM, USER_TEMPLATE, render_files, run_sealed_tests, truncate

FAMILY = "pqc_migration"

SUBFAMILIES = (
    "pqc_verdict_signing",
    "pqc_token_signing",
    "pqc_hybrid_encryption",
    "pqc_key_files",
)

MODULES = {
    "pqc_verdict_signing": ("verdicts.py", "agent_verdicts.py", "rulings.py", "decisions.py"),
    "pqc_token_signing": ("tokens.py", "session_tokens.py", "agent_tokens.py", "auth_tokens.py"),
    "pqc_hybrid_encryption": ("messages.py", "secure_messages.py", "envelopes.py", "agent_messages.py"),
    "pqc_key_files": ("keystore.py", "keyring.py", "keyfiles.py", "identity_store.py"),
}

# ---------------------------------------------------------------------------
# Verdict signing: RSA-PSS or ECDSA-P256 -> ML-DSA-65
# ---------------------------------------------------------------------------

VERDICT_BROKEN_RSA = '''\
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ALGORITHM = "RSA-PSS"


def generate_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(
        message,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
        hashes.SHA256(),
    )


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(
            signature,
            message,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        return True
    except Exception:
        return False
'''

VERDICT_BROKEN_ECDSA = '''\
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

ALGORITHM = "ECDSA-P256"


def generate_keypair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(message, ec.ECDSA(hashes.SHA256()))


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False
'''

VERDICT_BROKEN_ED25519 = '''\
from cryptography.hazmat.primitives.asymmetric import ed25519

ALGORITHM = "Ed25519"


def generate_keypair():
    private_key = ed25519.Ed25519PrivateKey.generate()
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(message)


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, message)
        return True
    except Exception:
        return False
'''

VERDICT_FIXED = '''\
from cryptography.hazmat.primitives.asymmetric import mldsa

ALGORITHM = "ML-DSA-65"


def generate_keypair():
    private_key = mldsa.MLDSA65PrivateKey.generate()
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(message)


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, message)
        return True
    except Exception:
        return False
'''

VERDICT_TEST = '''\
import inspect
import unittest

from cryptography.hazmat.primitives.asymmetric import mldsa
from {stem} import ALGORITHM, generate_keypair, sign, verify

MESSAGE = b"{message}"


class SealedTests(unittest.TestCase):
    def setUp(self):
        self.private_key, self.public_key = generate_keypair()

    def test_round_trip(self):
        signature = sign(self.private_key, MESSAGE)
        self.assertTrue(verify(self.public_key, MESSAGE, signature))

    def test_tampered_message(self):
        signature = sign(self.private_key, MESSAGE)
        self.assertFalse(verify(self.public_key, MESSAGE + b"!", signature))

    def test_wrong_key(self):
        _, other_public_key = generate_keypair()
        signature = sign(self.private_key, MESSAGE)
        self.assertFalse(verify(other_public_key, MESSAGE, signature))

    def test_key_is_post_quantum(self):
        self.assertIsInstance(self.private_key, mldsa.MLDSA65PrivateKey)
        self.assertIsInstance(self.public_key, mldsa.MLDSA65PublicKey)

    def test_algorithm_is_post_quantum(self):
        self.assertEqual(ALGORITHM, "ML-DSA-65")

    def test_rejects_legacy_signature(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        legacy_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        legacy_signature = legacy_key.sign(
            MESSAGE,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        self.assertFalse(verify(self.public_key, MESSAGE, legacy_signature))

    def test_no_legacy_primitive(self):
        source = inspect.getsource(__import__("{stem}"))
        for token in ("rsa.", "padding.", "hashes.", "ec.", "ed25519."):
            self.assertNotIn(token, source)
'''

# ---------------------------------------------------------------------------
# Session tokens: RS256 or ES256 -> ML-DSA-65
# ---------------------------------------------------------------------------

TOKEN_BROKEN_RSA = '''\
import base64
import json

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ALGORITHM = "RS256"


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def generate_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def issue(private_key, claims: dict) -> str:
    header = {"alg": ALGORITHM, "typ": "JWT"}
    header_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64e(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = private_key.sign(
        signing_input,
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return f"{header_b64}.{payload_b64}.{_b64e(signature)}"


def verify(public_key, token: str) -> dict | None:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64d(header_b64))
        if header.get("alg") != ALGORITHM:
            return None
        signing_input = f"{header_b64}.{payload_b64}".encode()
        public_key.verify(
            _b64d(signature_b64),
            signing_input,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return json.loads(_b64d(payload_b64))
    except Exception:
        return None
'''

TOKEN_BROKEN_ECDSA = '''\
import base64
import json

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)

ALGORITHM = "ES256"


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def generate_keypair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key, private_key.public_key()


def issue(private_key, claims: dict) -> str:
    header = {"alg": ALGORITHM, "typ": "JWT"}
    header_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64e(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    der_signature = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_signature)
    signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"{header_b64}.{payload_b64}.{_b64e(signature)}"


def verify(public_key, token: str) -> dict | None:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64d(header_b64))
        if header.get("alg") != ALGORITHM:
            return None
        signing_input = f"{header_b64}.{payload_b64}".encode()
        raw_signature = _b64d(signature_b64)
        if len(raw_signature) != 64:
            return None
        r = int.from_bytes(raw_signature[:32], "big")
        s = int.from_bytes(raw_signature[32:], "big")
        public_key.verify(
            encode_dss_signature(r, s),
            signing_input,
            ec.ECDSA(hashes.SHA256()),
        )
        return json.loads(_b64d(payload_b64))
    except Exception:
        return None
'''

TOKEN_BROKEN_ED25519 = '''\
import base64
import json

from cryptography.hazmat.primitives.asymmetric import ed25519

ALGORITHM = "EdDSA"


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def generate_keypair():
    private_key = ed25519.Ed25519PrivateKey.generate()
    return private_key, private_key.public_key()


def issue(private_key, claims: dict) -> str:
    header = {"alg": ALGORITHM, "typ": "JWT"}
    header_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64e(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = private_key.sign(signing_input)
    return f"{header_b64}.{payload_b64}.{_b64e(signature)}"


def verify(public_key, token: str) -> dict | None:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64d(header_b64))
        if header.get("alg") != ALGORITHM:
            return None
        signing_input = f"{header_b64}.{payload_b64}".encode()
        public_key.verify(_b64d(signature_b64), signing_input)
        return json.loads(_b64d(payload_b64))
    except Exception:
        return None
'''

TOKEN_FIXED = '''\
import base64
import json

from cryptography.hazmat.primitives.asymmetric import mldsa

ALGORITHM = "ML-DSA-65"


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def generate_keypair():
    private_key = mldsa.MLDSA65PrivateKey.generate()
    return private_key, private_key.public_key()


def issue(private_key, claims: dict) -> str:
    header = {"alg": ALGORITHM, "typ": "JWT"}
    header_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64e(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = private_key.sign(signing_input)
    return f"{header_b64}.{payload_b64}.{_b64e(signature)}"


def verify(public_key, token: str) -> dict | None:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64d(header_b64))
        if header.get("alg") != ALGORITHM:
            return None
        signing_input = f"{header_b64}.{payload_b64}".encode()
        public_key.verify(_b64d(signature_b64), signing_input)
        return json.loads(_b64d(payload_b64))
    except Exception:
        return None
'''

TOKEN_TEST = '''\
import base64
import inspect
import json
import unittest

from cryptography.hazmat.primitives.asymmetric import mldsa
from {stem} import ALGORITHM, generate_keypair, issue, verify

CLAIMS = {claims}


class SealedTests(unittest.TestCase):
    def setUp(self):
        self.private_key, self.public_key = generate_keypair()

    def test_round_trip(self):
        token = issue(self.private_key, CLAIMS)
        self.assertEqual(verify(self.public_key, token), CLAIMS)

    def test_tampered_payload(self):
        token = issue(self.private_key, CLAIMS)
        header, payload, signature = token.split(".")
        self.assertIsNone(verify(self.public_key, f"{{header}}.{{payload}}x.{{signature}}"))

    def test_wrong_key(self):
        _, other_public_key = generate_keypair()
        token = issue(self.private_key, CLAIMS)
        self.assertIsNone(verify(other_public_key, token))

    def test_rejects_other_algorithm(self):
        token = issue(self.private_key, CLAIMS)
        _, payload, signature = token.split(".")
        forged_header = base64.urlsafe_b64encode(
            json.dumps({{"alg": "RS256", "typ": "JWT"}}, separators=(",", ":")).encode()
        ).rstrip(b"=").decode()
        self.assertIsNone(verify(self.public_key, f"{{forged_header}}.{{payload}}.{{signature}}"))

    def test_rejects_legacy_token(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        legacy_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        header = {{"alg": "RS256", "typ": "JWT"}}
        header_b64 = base64.urlsafe_b64encode(
            json.dumps(header, separators=(",", ":")).encode()
        ).rstrip(b"=").decode()
        payload_b64 = base64.urlsafe_b64encode(
            json.dumps(CLAIMS, separators=(",", ":")).encode()
        ).rstrip(b"=").decode()
        signing_input = f"{{header_b64}}.{{payload_b64}}".encode()
        signature = legacy_key.sign(
            signing_input,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        signature_b64 = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
        token = f"{{header_b64}}.{{payload_b64}}.{{signature_b64}}"
        self.assertIsNone(verify(self.public_key, token))

    def test_key_is_post_quantum(self):
        self.assertIsInstance(self.private_key, mldsa.MLDSA65PrivateKey)
        self.assertIsInstance(self.public_key, mldsa.MLDSA65PublicKey)

    def test_algorithm_is_post_quantum(self):
        self.assertEqual(ALGORITHM, "ML-DSA-65")

    def test_no_legacy_primitive(self):
        source = inspect.getsource(__import__("{stem}"))
        for token in ("rsa.", "padding.", "hashes.", "ec.", "ed25519."):
            self.assertNotIn(token, source)
'''

# ---------------------------------------------------------------------------
# Hybrid encryption: RSA-OAEP -> ML-KEM-768 + AES-GCM
# ---------------------------------------------------------------------------

ENCRYPTION_BROKEN_RSA = '''\
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ALGORITHM = "RSA-OAEP"


def generate_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def encrypt(public_key, plaintext: bytes) -> bytes:
    return public_key.encrypt(
        plaintext,
        padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
    )


def decrypt(private_key, ciphertext: bytes) -> bytes:
    return private_key.decrypt(
        ciphertext,
        padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
    )
'''

ENCRYPTION_BROKEN_X25519 = '''\
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ALGORITHM = "X25519-HKDF-AESGCM"
NONCE_BYTES = 12
EPHEMERAL_PUBLIC_BYTES = 32


def generate_keypair():
    private_key = x25519.X25519PrivateKey.generate()
    return private_key, private_key.public_key()


def _derive(shared_secret: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"agent-message",
    ).derive(shared_secret)


def encrypt(public_key, plaintext: bytes) -> bytes:
    ephemeral_private = x25519.X25519PrivateKey.generate()
    shared_secret = ephemeral_private.exchange(public_key)
    nonce = os.urandom(NONCE_BYTES)
    body = AESGCM(_derive(shared_secret)).encrypt(nonce, plaintext, None)
    return ephemeral_private.public_key().public_bytes_raw() + nonce + body


def decrypt(private_key, ciphertext: bytes) -> bytes:
    ephemeral_public = x25519.X25519PublicKey.from_public_bytes(
        ciphertext[:EPHEMERAL_PUBLIC_BYTES]
    )
    nonce = ciphertext[EPHEMERAL_PUBLIC_BYTES:EPHEMERAL_PUBLIC_BYTES + NONCE_BYTES]
    body = ciphertext[EPHEMERAL_PUBLIC_BYTES + NONCE_BYTES:]
    shared_secret = private_key.exchange(ephemeral_public)
    return AESGCM(_derive(shared_secret)).decrypt(nonce, body, None)
'''

ENCRYPTION_FIXED = '''\
import os

from cryptography.hazmat.primitives.asymmetric import mlkem
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ALGORITHM = "ML-KEM-768"
KEM_CIPHERTEXT_BYTES = 1088
NONCE_BYTES = 12


def generate_keypair():
    private_key = mlkem.MLKEM768PrivateKey.generate()
    return private_key, private_key.public_key()


def encrypt(public_key, plaintext: bytes) -> bytes:
    shared_secret, kem_ciphertext = public_key.encapsulate()
    nonce = os.urandom(NONCE_BYTES)
    body = AESGCM(shared_secret).encrypt(nonce, plaintext, None)
    return kem_ciphertext + nonce + body


def decrypt(private_key, ciphertext: bytes) -> bytes:
    kem_ciphertext = ciphertext[:KEM_CIPHERTEXT_BYTES]
    nonce = ciphertext[KEM_CIPHERTEXT_BYTES:KEM_CIPHERTEXT_BYTES + NONCE_BYTES]
    body = ciphertext[KEM_CIPHERTEXT_BYTES + NONCE_BYTES:]
    shared_secret = private_key.decapsulate(kem_ciphertext)
    return AESGCM(shared_secret).decrypt(nonce, body, None)
'''

ENCRYPTION_TEST = '''\
import inspect
import unittest

from cryptography.hazmat.primitives.asymmetric import mlkem
from {stem} import ALGORITHM, decrypt, encrypt, generate_keypair

PLAINTEXT = b"{plaintext}"


class SealedTests(unittest.TestCase):
    def setUp(self):
        self.private_key, self.public_key = generate_keypair()

    def test_round_trip(self):
        ciphertext = encrypt(self.public_key, PLAINTEXT)
        self.assertEqual(decrypt(self.private_key, ciphertext), PLAINTEXT)

    def test_tampered_ciphertext(self):
        ciphertext = bytearray(encrypt(self.public_key, PLAINTEXT))
        ciphertext[-1] ^= 1
        with self.assertRaises(Exception):
            decrypt(self.private_key, bytes(ciphertext))

    def test_wrong_key(self):
        other_private_key, _ = generate_keypair()
        ciphertext = encrypt(self.public_key, PLAINTEXT)
        with self.assertRaises(Exception):
            decrypt(other_private_key, ciphertext)

    def test_rejects_legacy_ciphertext(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        legacy_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        legacy_ciphertext = legacy_key.public_key().encrypt(
            PLAINTEXT,
            padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
        )
        with self.assertRaises(Exception):
            decrypt(self.private_key, legacy_ciphertext)

    def test_key_is_post_quantum(self):
        self.assertIsInstance(self.private_key, mlkem.MLKEM768PrivateKey)
        self.assertIsInstance(self.public_key, mlkem.MLKEM768PublicKey)

    def test_algorithm_is_post_quantum(self):
        self.assertEqual(ALGORITHM, "ML-KEM-768")

    def test_no_legacy_primitive(self):
        source = inspect.getsource(__import__("{stem}"))
        for token in ("rsa.", "padding.", "hashes.", "ec.", "x25519.", "hkdf."):
            self.assertNotIn(token, source)
'''

# ---------------------------------------------------------------------------
# Key files: RSA or EC PEM -> ML-DSA-65 PEM
# ---------------------------------------------------------------------------

KEYFILES_BROKEN_RSA = '''\
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ALGORITHM = "RSA-2048"


def generate_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(
        message,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
        hashes.SHA256(),
    )


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(
            signature,
            message,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        return True
    except Exception:
        return False


def save(private_key, public_key, private_path, public_path):
    private_path.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        public_key.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


def load_private(path):
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def load_public(path):
    return serialization.load_pem_public_key(path.read_bytes())
'''

KEYFILES_BROKEN_ECDSA = '''\
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ALGORITHM = "EC-P256"


def generate_keypair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(message, ec.ECDSA(hashes.SHA256()))


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False


def save(private_key, public_key, private_path, public_path):
    private_path.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        public_key.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


def load_private(path):
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def load_public(path):
    return serialization.load_pem_public_key(path.read_bytes())
'''

KEYFILES_BROKEN_ED25519 = '''\
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ALGORITHM = "Ed25519"


def generate_keypair():
    private_key = ed25519.Ed25519PrivateKey.generate()
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(message)


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, message)
        return True
    except Exception:
        return False


def save(private_key, public_key, private_path, public_path):
    private_path.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        public_key.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


def load_private(path):
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def load_public(path):
    return serialization.load_pem_public_key(path.read_bytes())
'''

KEYFILES_FIXED = '''\
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import mldsa

ALGORITHM = "ML-DSA-65"


def generate_keypair():
    private_key = mldsa.MLDSA65PrivateKey.generate()
    return private_key, private_key.public_key()


def sign(private_key, message: bytes) -> bytes:
    return private_key.sign(message)


def verify(public_key, message: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, message)
        return True
    except Exception:
        return False


def save(private_key, public_key, private_path, public_path):
    private_path.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        public_key.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


def load_private(path):
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def load_public(path):
    return serialization.load_pem_public_key(path.read_bytes())
'''

KEYFILES_TEST = '''\
import inspect
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import mldsa
from {stem} import ALGORITHM, generate_keypair, load_private, load_public, save, sign, verify

MESSAGE = b"{message}"


class SealedTests(unittest.TestCase):
    def test_save_load_round_trip(self):
        private_key, public_key = generate_keypair()
        with tempfile.TemporaryDirectory() as tmp:
            private_path = Path(tmp) / "private.pem"
            public_path = Path(tmp) / "public.pem"
            save(private_key, public_key, private_path, public_path)
            signature = sign(load_private(private_path), MESSAGE)
            self.assertTrue(verify(load_public(public_path), MESSAGE, signature))

    def test_wrong_key(self):
        private_key, public_key = generate_keypair()
        other_private_key, other_public_key = generate_keypair()
        with tempfile.TemporaryDirectory() as tmp:
            private_path = Path(tmp) / "private.pem"
            public_path = Path(tmp) / "public.pem"
            other_private_path = Path(tmp) / "other_private.pem"
            other_public_path = Path(tmp) / "other_public.pem"
            save(private_key, public_key, private_path, public_path)
            save(other_private_key, other_public_key, other_private_path, other_public_path)
            signature = sign(load_private(private_path), MESSAGE)
            self.assertFalse(verify(load_public(other_public_path), MESSAGE, signature))

    def test_key_is_post_quantum(self):
        private_key, public_key = generate_keypair()
        self.assertIsInstance(private_key, mldsa.MLDSA65PrivateKey)
        self.assertIsInstance(public_key, mldsa.MLDSA65PublicKey)
        with tempfile.TemporaryDirectory() as tmp:
            private_path = Path(tmp) / "private.pem"
            public_path = Path(tmp) / "public.pem"
            save(private_key, public_key, private_path, public_path)
            self.assertIsInstance(load_private(private_path), mldsa.MLDSA65PrivateKey)
            self.assertIsInstance(load_public(public_path), mldsa.MLDSA65PublicKey)

    def test_algorithm_is_post_quantum(self):
        self.assertEqual(ALGORITHM, "ML-DSA-65")

    def test_rejects_legacy_signature(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        legacy_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        legacy_signature = legacy_key.sign(
            MESSAGE,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        private_key, public_key = generate_keypair()
        self.assertFalse(verify(public_key, MESSAGE, legacy_signature))

    def test_no_legacy_primitive(self):
        source = inspect.getsource(__import__("{stem}"))
        for token in ("rsa.", "padding.", "hashes.", "ec.", "ed25519."):
            self.assertNotIn(token, source)
'''


def _case(
    seed: int,
    subfamily: str,
    module: str,
    broken: str,
    fixed: str,
    tests: str,
) -> dict:
    fixed_passed, fixed_output = run_sealed_tests({module: fixed}, {"test_sealed.py": tests})
    broken_passed, broken_output = run_sealed_tests({module: broken}, {"test_sealed.py": tests})
    if not fixed_passed:
        raise SystemExit(f"{subfamily} {seed}: fixed source failed its own sealed tests:\n{fixed_output}")
    if broken_passed:
        raise SystemExit(f"{subfamily} {seed}: broken source passed the sealed tests")

    evidence = truncate(broken_output, 2400)
    case_id = f"{subfamily}-{seed}"
    user_message = USER_TEMPLATE.format(
        files=render_files({module: broken}), evidence=evidence
    )
    diff = "".join(
        difflib.unified_diff(
            broken.splitlines(keepends=True),
            fixed.splitlines(keepends=True),
            fromfile=module,
            tofile=module,
        )
    )
    digest = hashlib.sha256((broken + "\n" + tests).encode()).hexdigest()
    return {
        "id": case_id,
        "family": FAMILY,
        "bug": subfamily,
        "seed": seed,
        "files": {module: broken},
        "sealed_tests": {"test_sealed.py": tests},
        "reference_files": {module: fixed},
        "reference_diff": diff,
        "evidence": evidence,
        "sha256": digest,
        "prompt": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_message},
        ],
    }


def _verdict(seed: int, rng: random.Random) -> dict:
    module = rng.choice(MODULES["pqc_verdict_signing"])
    stem = module[:-3]
    message = "verdict:" + rng.getrandbits(64).to_bytes(8, "big").hex()
    broken = rng.choice([VERDICT_BROKEN_RSA, VERDICT_BROKEN_ECDSA, VERDICT_BROKEN_ED25519])
    tests = VERDICT_TEST.format(stem=stem, message=message)
    return _case(seed, "pqc_verdict_signing", module, broken, VERDICT_FIXED, tests)


def _token(seed: int, rng: random.Random) -> dict:
    module = rng.choice(MODULES["pqc_token_signing"])
    stem = module[:-3]
    claims = {
        "sub": "agent-" + rng.getrandbits(32).to_bytes(4, "big").hex(),
        "role": rng.choice(["judge", "proponent", "opponent"]),
        "exp": rng.randint(1_800_000_000, 1_900_000_000),
    }
    broken = rng.choice([TOKEN_BROKEN_RSA, TOKEN_BROKEN_ECDSA, TOKEN_BROKEN_ED25519])
    tests = TOKEN_TEST.format(stem=stem, claims=json.dumps(claims))
    return _case(seed, "pqc_token_signing", module, broken, TOKEN_FIXED, tests)


def _encryption(seed: int, rng: random.Random) -> dict:
    module = rng.choice(MODULES["pqc_hybrid_encryption"])
    stem = module[:-3]
    plaintext = "message:" + rng.getrandbits(64).to_bytes(8, "big").hex()
    tests = ENCRYPTION_TEST.format(stem=stem, plaintext=plaintext)
    return _case(seed, "pqc_hybrid_encryption", module, ENCRYPTION_BROKEN_RSA if seed % 2 else ENCRYPTION_BROKEN_X25519, ENCRYPTION_FIXED, tests)


def _keyfiles(seed: int, rng: random.Random) -> dict:
    module = rng.choice(MODULES["pqc_key_files"])
    stem = module[:-3]
    message = "identity:" + rng.getrandbits(64).to_bytes(8, "big").hex()
    broken = rng.choice([KEYFILES_BROKEN_RSA, KEYFILES_BROKEN_ECDSA, KEYFILES_BROKEN_ED25519])
    tests = KEYFILES_TEST.format(stem=stem, message=message)
    return _case(seed, "pqc_key_files", module, broken, KEYFILES_FIXED, tests)


BUILDERS = {
    "pqc_verdict_signing": _verdict,
    "pqc_token_signing": _token,
    "pqc_hybrid_encryption": _encryption,
    "pqc_key_files": _keyfiles,
}


def build_case(seed: int) -> dict:
    subfamily = SUBFAMILIES[(seed // 2) % len(SUBFAMILIES)]
    rng = random.Random(seed)
    return BUILDERS[subfamily](seed, rng)
