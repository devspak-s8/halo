# Data

Two artifacts per case:

1. A training row in Halo's SFT format.
2. A sealed eval case, held out from training.

Two families share the format:

- `token_auth`: repair a broken HS256 verifier.
- `pqc_migration`: migrate legacy cryptography to ML-DSA-65 or ML-KEM-768.

## Training row

Halo SFT reads one `prompt` column: a list of role/content messages. The last
message is the assistant turn.

```json
{"prompt": [
  {"role": "system", "content": "You are the Proponent ..."},
  {"role": "user", "content": "ARTIFACT\n### FILE: auth.py\n```python\n...\n```\n\nSEALED TEST OUTPUT\n...\n\nReturn the corrected file(s) only."},
  {"role": "assistant", "content": "### FILE: auth.py\n```python\n...\n```"}
]}
```

The model sees the artifact and the failing test output. It does not see the
sealed test source. The fix is a full corrected file, not a patch, so no
`git apply` or `patch` is needed in the eval image.

Sample fields:

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | stable case id |
| `family` | string | `token_auth` or `pqc_migration` |
| `bug` | string | planted defect or PQC sub-family |
| `prompt` | list | Halo SFT conversation |

## Sealed eval case

```json
{
  "id": "token_auth-skip_expiry-9000",
  "family": "token_auth",
  "bug": "skip_expiry",
  "files": {"auth.py": "..."},
  "sealed_tests": {"test_sealed.py": "..."},
  "reference_files": {"auth.py": "..."},
  "reference_diff": "...",
  "evidence": "...",
  "prompt": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}],
  "sha256": "..."
}
```

`files` is the broken artifact. `sealed_tests` is never shown to the model.
`reference_files` drives the mock harness. `sha256` covers artifact plus tests
so duplicates are detectable.

## Generation

`python -m zyntry.data.generate --family token_auth` plants one of four
test-detectable bugs in a small HS256 token verifier:

- `accept_none_alg`: accepts a header whose algorithm is not HS256.
- `skip_signature`: never verifies the HMAC signature.
- `skip_expiry`: never checks the `exp` claim.
- `skip_future_iat`: never rejects a token issued in the future.

`python -m zyntry.data.generate --family pqc_migration` builds a small Python
service that signs, encrypts or stores keys with a legacy primitive. The model
must migrate it to a NIST post-quantum primitive using the real
`cryptography` 50.0.1 APIs already in the Halo image.

| Sub-family | Legacy input | Post-quantum target |
| --- | --- | --- |
| `pqc_verdict_signing` | RSA-PSS, ECDSA-P256 or Ed25519 | ML-DSA-65 |
| `pqc_token_signing` | RS256, ES256 or EdDSA | ML-DSA-65 |
| `pqc_hybrid_encryption` | RSA-OAEP or X25519 + HKDF + AES-GCM | ML-KEM-768 + AES-GCM |
| `pqc_key_files` | RSA, EC or Ed25519 PEM | ML-DSA-65 PEM |

The sealed tests check functional round-trip, tampered input rejection, wrong
key rejection, algorithm confusion, rejection of a legacy signature or
ciphertext, the post-quantum key type, and that the old primitive is gone.
This is migration, not inventing cryptography: the target is FIPS 203
(ML-KEM-768) or FIPS 204 (ML-DSA-65).

The generator runs the sealed tests against both the broken and the fixed
source. It refuses to emit a case unless the broken source fails and the
fixed source passes. That check is the quality gate for the data.

## Splits

- Training seeds: 1000 and up.
- Eval seeds: 9000 and up.
- Fresh items: a seed the judges choose.
- Near-duplicate check: `python -m zyntry.eval.contamination`.

The committed samples are small. The full training set and the full eval set
are uploaded to the Hugging Face Hub, not committed to this repository.

## Provenance

Every case records its generator, seed, family and bug. When courtroom
verdicts are added to the training set, the row id keeps the verdict id and
the manifest records the model that proposed the repair. Synthetic template
rows and verdict-derived rows are tagged separately so the writeup can report
them apart.
