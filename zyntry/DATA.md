# Data

Two artifacts per case:

1. A training row in Halo's SFT format.
2. A sealed eval case, held out from training.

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
| `family` | string | template family, e.g. `token_auth` |
| `bug` | string | planted defect name |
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

`python -m zyntry.data.generate` plants one of four test-detectable bugs in a
small HS256 token verifier:

- `accept_none_alg`: accepts a header whose algorithm is not HS256.
- `skip_signature`: never verifies the HMAC signature.
- `skip_expiry`: never checks the `exp` claim.
- `skip_future_iat`: never rejects a token issued in the future.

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
