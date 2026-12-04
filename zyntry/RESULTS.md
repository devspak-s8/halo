# Results

No model numbers yet. The base model and the adapter have not been scored.
The build machine has no GPU, no Halo image and no credentials, so training
and the base-model eval are blocked.

## Harness check (not a model result)

| Check | Result |
| --- | --- |
| Mock reference fixes | 20/20 sealed cases pass |
| Mock broken artifacts | 0/20 sealed cases pass |
| Row validator, 1,000-row set | 1,000/1,000 rows valid, 1,000 unique ids |
| Contamination, 1,000 train rows vs 20 eval cases | max Jaccard 0.2642, threshold 0.6, no pair over threshold |

The mock reference returns the stored reference fix, so it proves the harness
can pass. The mock broken returns the original artifact, so it proves the
sealed tests fail the broken code. Neither is a model measurement.

## Data

- 8 committed sample rows: 4 `token_auth`, 4 `pqc_migration`.
- 20 committed held-out eval cases: 10 `token_auth`, 10 `pqc_migration`.
- 1,000-row training set generated locally, not committed.
- PQC sub-families: verdict signing, token signing, hybrid encryption, key
  files.
- Legacy variants: RSA-PSS, ECDSA-P256, Ed25519, RS256, ES256, EdDSA,
  RSA-OAEP, X25519.
- Targets: ML-DSA-65 (FIPS 204) and ML-KEM-768 (FIPS 203), using the real
  `cryptography` 50.0.1 package already in the Halo image.

## What is not measured

- Base model pass rate.
- Adapter pass rate.
- Training loss, peak memory or wall time.
- Generalization to fresh items or an unseen family.
- Any security claim about the migrated code.

## Next measurement

```bash
python -m zyntry.eval.score --cases zyntry/eval/cases \
  --model hf --model-id Qwen/Qwen3-4B-Instruct-2507 \
  --max-new-tokens 1536 --seeds 0 1 2
```

Then the same command with `--adapter-id <hub-id>`. Greedy decoding is
deterministic, so the reported interval is over the 20 cases in one run, not
over the three repeats. A number goes into `competition/submission.yaml` only
after it comes out of this command.
