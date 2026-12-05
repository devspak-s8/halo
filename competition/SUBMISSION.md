# Submission

## Track

- Track: `ft-hf`
- Model: `Qwen/Qwen3-4B-Instruct-2507`
- Category (optimization tracks): not applicable
- Reference row (optimization tracks): not applicable
- Best-use tracks: `modal`, `white-circle`
- Team lead: `@devspak-s8`
- Branch of the public fork that holds the final code: `work`

## What changed and why

We post-train Qwen3-4B-Instruct-2507 with Halo to repair broken Python
artifacts and migrate legacy cryptography to post-quantum standards against
sealed `unittest` suites. Each training row comes from the Zyntry Verdict
courtroom loop: the broken artifact, the exact failing-test evidence, and a
fix that passes the sealed suite. The model returns corrected files rather
than a patch, so evaluation needs no patch tool and no network.

Two families are implemented:

- `token_auth`: repair an HS256 verifier that skips a security check.
- `pqc_migration`: migrate RSA, ECDSA, Ed25519 or X25519 code to ML-DSA-65
  (FIPS 204) or ML-KEM-768 (FIPS 203) using the real `cryptography` 50.0.1
  package already in the Halo image.

The PQC sealed tests check functional round-trip, tampered input, wrong key,
algorithm confusion, rejection of a legacy signature or ciphertext, the
post-quantum key type, and that the old primitive is gone.

## Result

Measured on one Modal H100 with the public Halo 1.3.0 image, on 20 held-out
cases (seeds 9000-9019), greedy decoding, max 1536 new tokens, three repeats:

| Model | Passed | Pass rate | Wilson 95% |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | 0.45 | 0.258 to 0.658 |
| Fixer adapter, checkpoint-60 | 20/20 | 1.00 | 0.839 to 1.000 |

Per family: `token_auth` 7/10 to 10/10, `pqc_migration` 2/10 to 10/10. The
base model hallucinates the exact `cryptography` 50.0.1 APIs. The adapter
fixes the factory calls, imports, key serialization, ECDSA path and expiry
check.

The 20/20 is on held-out seeds but the same template families as training.
It is not proof of general code migration. A fresh 20-case run with seeds
10000-10019 is in progress; the result will be added to the writeup.

## How to reproduce

```bash
# the one command from run.command in submission.yaml
python -m zyntry.eval.score --cases zyntry/eval/cases --model hf \
  --model-id Qwen/Qwen3-4B-Instruct-2507 --max-new-tokens 1536 --seeds 0 1 2
```

The adapter is scored with the same command plus
`--adapter-id <finetune.checkpoint>`. Hardware: one H100. The base eval took
12 minutes; the adapter eval took 17 minutes. The 3 repeats are deterministic,
so the interval is over the 20 cases in one run, not over the repeats.

## Training

- LoRA r=64, alpha=128, 132,120,576 trainable parameters (3.18%).
- 60 optimizer steps, 3 epochs, 311 packed examples.
- 459.3s on one Modal H100.
- Final average train loss 0.03417; final step loss 2.819e-05.
- Checkpoint-60.

## What it builds on

Halo (`whitecircle/halo`) is the training framework. The fixer data,
generator and evaluation are ours. The PQC targets are the NIST standards
FIPS 203 and FIPS 204; the `cryptography` package implements them.

## Limits

The held-out cases use the same template families as training. The sealed
tests check functional behavior, not side channels, key management, protocol
design or supply chain. The base model passes 9/20 and the adapter passes 20/20
on the official 20 cases. Generalization to fresh seeds and real-world code is
not established yet. No speed or memory claims beyond the measured training
run.

## Acknowledgment

Rules read and accepted by: TBD
