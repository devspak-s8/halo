# Submission

## Track

- Track: `ft-hf`
- Model: `Qwen/Qwen3-4B-Instruct-2507`
- Category (optimization tracks): not applicable
- Reference row (optimization tracks): not applicable
- Best-use tracks: `modal`, `openrouter`, `white-circle` (planned; not yet used at skeleton stage)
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
post-quantum key type, and that the old primitive is gone. The same command
scores the base model and the adapter on held-out seeds, and reports pass
rate with Wilson intervals. This is a skeleton: the generator, validator and
harness run end to end; the model and numbers are pending.

## Result

No measured numbers yet. `result.baseline` and `result.value` in the manifest
are `null` until the base model and the adapter are scored with the same
command on the held-out eval set, three repeats. Greedy decoding is
deterministic, so the reported interval is over the 20 cases in one run, not
over the repeats. The mock harness passes 20/20 sealed cases on the reference
fixes and 0/20 on the broken artifacts; that checks the harness, not the
model.

## How to reproduce

```bash
# the one command from run.command in submission.yaml
python -m zyntry.eval.score --cases zyntry/eval/cases --model hf \
  --model-id Qwen/Qwen3-4B-Instruct-2507 --max-new-tokens 1536 --seeds 0 1 2
```

The adapter is scored with the same command plus
`--adapter-id <finetune.checkpoint>`. GPUs: one. GPU type and minutes: not yet
measured, so `run.hardware` is empty and `run.minutes` is `null`.

## What it builds on

Nothing yet. Halo (`whitecircle/halo`) is the training framework. The fixer
data, generator and evaluation are ours. The PQC targets are the NIST
standards FIPS 203 and FIPS 204; the `cryptography` package implements them.

## Limits

Skeleton stage. Two template families are implemented: HS256 token-auth repair
and post-quantum migration from RSA, ECDSA, Ed25519 or X25519 to ML-DSA-65 or
ML-KEM-768. The model is not trained yet. No benchmark numbers exist.
Generalization beyond Python `unittest` repair and these migration patterns is
untested. No speed or memory claims are made.

## Acknowledgment

Not filled yet: the Competition Terms have not been read in full.

- Rules read and accepted by: TBD
