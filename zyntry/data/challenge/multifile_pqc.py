"""Multi-file PQC migration: settings, crypto box and message service.

The model has to migrate RSA-OAEP to ML-KEM-768 plus AES-GCM and update the
caller that still assumes a 256-byte RSA ciphertext.  This is the only
challenge family with more than one source file.
"""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "multifile_pqc"
BUGS = ("legacy_rsa", "no_aead", "service_length", "service_alg")

SETTINGS_BROKEN = '''\
ALGORITHM = "RSA-OAEP"
RSA_CIPHERTEXT_BYTES = 256
'''

SETTINGS_FIXED = '''\
ALGORITHM = "ML-KEM-768"
KEM_CIPHERTEXT_BYTES = 1088
NONCE_BYTES = 12
'''

CRYPTO_BROKEN = '''\
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from settings import ALGORITHM


def generate_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def encrypt(public_key, plaintext: bytes) -> bytes:
    return public_key.encrypt(
        plaintext,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )


def decrypt(private_key, ciphertext: bytes) -> bytes:
    return private_key.decrypt(
        ciphertext,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
'''

CRYPTO_FIXED = '''\
import os

from cryptography.hazmat.primitives.asymmetric import mlkem
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from settings import ALGORITHM, KEM_CIPHERTEXT_BYTES, NONCE_BYTES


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

CRYPTO_NO_AEAD = '''\
from cryptography.hazmat.primitives.asymmetric import mlkem

from settings import ALGORITHM, KEM_CIPHERTEXT_BYTES


def generate_keypair():
    private_key = mlkem.MLKEM768PrivateKey.generate()
    return private_key, private_key.public_key()


def encrypt(public_key, plaintext: bytes) -> bytes:
    shared_secret, kem_ciphertext = public_key.encapsulate()
    return kem_ciphertext + shared_secret


def decrypt(private_key, ciphertext: bytes) -> bytes:
    kem_ciphertext = ciphertext[:KEM_CIPHERTEXT_BYTES]
    return private_key.decapsulate(kem_ciphertext)
'''

SERVICE_BROKEN = '''\
from crypto_box import ALGORITHM, decrypt, encrypt
from settings import RSA_CIPHERTEXT_BYTES


def pack(public_key, message: str) -> dict:
    body = encrypt(public_key, message.encode())
    return {"alg": ALGORITHM, "body": body.hex()}


def unpack(private_key, envelope: dict) -> str:
    if envelope.get("alg") != ALGORITHM:
        raise ValueError("unsupported algorithm")
    body = bytes.fromhex(envelope["body"])
    if len(body) != RSA_CIPHERTEXT_BYTES:
        raise ValueError("bad ciphertext length")
    return decrypt(private_key, body).decode()
'''

SERVICE_FIXED = '''\
from crypto_box import ALGORITHM, decrypt, encrypt
from settings import KEM_CIPHERTEXT_BYTES, NONCE_BYTES


def pack(public_key, message: str) -> dict:
    body = encrypt(public_key, message.encode())
    return {"alg": ALGORITHM, "body": body.hex()}


def unpack(private_key, envelope: dict) -> str:
    if envelope.get("alg") != ALGORITHM:
        raise ValueError("unsupported algorithm")
    body = bytes.fromhex(envelope["body"])
    if len(body) < KEM_CIPHERTEXT_BYTES + NONCE_BYTES:
        raise ValueError("ciphertext too short")
    return decrypt(private_key, body).decode()
'''

SERVICE_LENGTH = '''\
from crypto_box import ALGORITHM, decrypt, encrypt
from settings import RSA_CIPHERTEXT_BYTES


def pack(public_key, message: str) -> dict:
    body = encrypt(public_key, message.encode())
    return {"alg": ALGORITHM, "body": body.hex()}


def unpack(private_key, envelope: dict) -> str:
    if envelope.get("alg") != ALGORITHM:
        raise ValueError("unsupported algorithm")
    body = bytes.fromhex(envelope["body"])
    if len(body) != RSA_CIPHERTEXT_BYTES:
        raise ValueError("bad ciphertext length")
    return decrypt(private_key, body).decode()
'''

SERVICE_ALG = '''\
from crypto_box import decrypt, encrypt


def pack(public_key, message: str) -> dict:
    body = encrypt(public_key, message.encode())
    return {"alg": "RSA-OAEP", "body": body.hex()}


def unpack(private_key, envelope: dict) -> str:
    if envelope.get("alg") != "RSA-OAEP":
        raise ValueError("unsupported algorithm")
    body = bytes.fromhex(envelope["body"])
    return decrypt(private_key, body).decode()
'''

TEST = '''\
import inspect
import unittest

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import mlkem, padding, rsa

import crypto_box
import message_service
import settings

MESSAGE = "wire-transfer: 42"


class SealedTests(unittest.TestCase):
    def setUp(self):
        self.private_key, self.public_key = crypto_box.generate_keypair()

    def test_round_trip(self):
        envelope = message_service.pack(self.public_key, MESSAGE)
        self.assertEqual(message_service.unpack(self.private_key, envelope), MESSAGE)

    def test_envelope_algorithm(self):
        envelope = message_service.pack(self.public_key, MESSAGE)
        self.assertEqual(envelope["alg"], settings.ALGORITHM)

    def test_settings_algorithm(self):
        self.assertEqual(settings.ALGORITHM, "ML-KEM-768")

    def test_keys_are_post_quantum(self):
        self.assertIsInstance(self.private_key, mlkem.MLKEM768PrivateKey)
        self.assertIsInstance(self.public_key, mlkem.MLKEM768PublicKey)

    def test_tampered_envelope(self):
        envelope = message_service.pack(self.public_key, MESSAGE)
        body = bytearray.fromhex(envelope["body"])
        body[-1] ^= 1
        with self.assertRaises(Exception):
            message_service.unpack(self.private_key, {"alg": envelope["alg"], "body": body.hex()})

    def test_wrong_key(self):
        other_private, _ = crypto_box.generate_keypair()
        envelope = message_service.pack(self.public_key, MESSAGE)
        with self.assertRaises(Exception):
            message_service.unpack(other_private, envelope)

    def test_rejects_legacy_rsa(self):
        legacy = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        body = legacy.public_key().encrypt(
            MESSAGE.encode(),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        with self.assertRaises(Exception):
            message_service.unpack(
                self.private_key, {"alg": "RSA-OAEP", "body": body.hex()}
            )

    def test_no_legacy_primitive(self):
        source = inspect.getsource(crypto_box)
        for token in ("rsa.", "padding.", "hashes."):
            self.assertNotIn(token, source)
'''


def files_for(bug: str) -> dict[str, str]:
    if bug == "legacy_rsa":
        return {
            "settings.py": SETTINGS_BROKEN,
            "crypto_box.py": CRYPTO_BROKEN,
            "message_service.py": SERVICE_BROKEN,
        }
    if bug == "no_aead":
        return {
            "settings.py": SETTINGS_FIXED,
            "crypto_box.py": CRYPTO_NO_AEAD,
            "message_service.py": SERVICE_FIXED,
        }
    if bug == "service_length":
        return {
            "settings.py": SETTINGS_FIXED,
            "crypto_box.py": CRYPTO_FIXED,
            "message_service.py": SERVICE_LENGTH,
        }
    if bug == "service_alg":
        return {
            "settings.py": SETTINGS_FIXED,
            "crypto_box.py": CRYPTO_FIXED,
            "message_service.py": SERVICE_ALG,
        }
    raise SystemExit(f"unknown bug: {bug}")


def build_all() -> list[dict]:
    reference = {
        "settings.py": SETTINGS_FIXED,
        "crypto_box.py": CRYPTO_FIXED,
        "message_service.py": SERVICE_FIXED,
    }
    cases = []
    for index, bug in enumerate(BUGS):
        cases.append(
            make_case(
                subfamily=SUBFAMILY,
                seed=71300 + index,
                files=files_for(bug),
                reference_files=reference,
                tests={"test_sealed.py": TEST},
                bug=bug,
            )
        )
    return cases
