# Zyntry Fixer

Post-train `Qwen/Qwen3-4B-Instruct-2507` with Halo to repair Python artifacts
and migrate legacy cryptography to post-quantum standards against sealed tests.
Training rows come from the Zyntry Verdict courtroom loop: a broken artifact,
the exact failing-test evidence, and a fix that passes the sealed suite.

Two families are implemented:

- `token_auth`: repair an HS256 token verifier that skips a security check.
- `pqc_migration`: migrate RSA, ECDSA, Ed25519 or X25519 code to ML-DSA-65 or
  ML-KEM-768 using the real `cryptography` package already in the Halo image.

Track: `ft-hf`. Status: skeleton. Both families are implemented and the harness
runs end to end. No benchmark numbers exist yet.

## Layout

```
zyntry/
  common.py              shared prompt format, file parser, Wilson interval
  RESULTS.md             measured harness checks; model numbers pending
  data/
    generate.py          generator: buggy artifact + sealed tests + verified fix
    pqc.py               post-quantum migration cases (four sub-families)
    validate.py          row-shape check before training or upload
    samples/             small committed sample (not the training set)
  eval/
    score.py             one command: score a model on sealed cases
    contamination.py     train/eval near-duplicate check
    cases/               held-out sealed cases (committed sample)
  train/
    qwen3-4b-fixer-lora.yaml
    README.md
```

## Contract

- Evaluation runs from a clean checkout of the public competition image.
- No installs, no API tokens, downloads only.
- Sealed tests use Python stdlib `unittest`. The PQC tests import the
  `cryptography` package that already ships in the image; nothing is installed.
- Every run finishes in a few minutes on one GPU.
- Three repeats, report pass rate and the per-run Wilson interval over cases.
  Greedy decoding is deterministic, so repeats are stability checks, not
  independent samples.
- The same command scores the base model and the adapter.

## Commands

```bash
# generate a small sample with both families (seeds 1000+ are training-side)
python -m zyntry.data.generate --family both --count 8 --seed 1000 \
  --out zyntry/data/samples --cases zyntry/data/samples/cases

# generate held-out eval cases with both families (seeds 9000+ are eval-side)
python -m zyntry.data.generate --family both --count 20 --seed 9000 \
  --out zyntry/data/generated --cases zyntry/eval/cases

# generate only one family
python -m zyntry.data.generate --family pqc_migration --count 10 --seed 2000 \
  --out zyntry/data/generated --cases zyntry/eval/cases

# validate rows
python -m zyntry.data.validate zyntry/data/generated/train.jsonl

# harness check, no GPU
python -m zyntry.eval.score --cases zyntry/eval/cases --model mock:reference
python -m zyntry.eval.score --cases zyntry/eval/cases --model mock:broken

# contamination check
python -m zyntry.eval.contamination \
  --train zyntry/data/generated/train.jsonl --cases zyntry/eval/cases

# real model
python -m zyntry.eval.score --cases zyntry/eval/cases \
  --model hf --model-id Qwen/Qwen3-4B-Instruct-2507 \
  --adapter-id <hub-id> --max-new-tokens 1536 --seeds 0 1 2
```

## Split policy

Training and eval seeds never overlap. The sample uses seeds 1000-1007; the
committed eval sample uses seeds 9000-9019. Fresh-item judging generates new
cases with a seed the judges choose:

```bash
python -m zyntry.data.generate --family both --count 10 --seed <judge-seed> \
  --out /tmp/fresh --cases /tmp/fresh/cases
```

## Mapping to the manifest

| Manifest field | Value |
| --- | --- |
| `track` | `ft-hf` |
| `extra.model` | `Qwen/Qwen3-4B-Instruct-2507` |
| `finetune.recipe` | `zyntry/train/qwen3-4b-fixer-lora.yaml` |
| `finetune.dataset_code` | `zyntry/data/generate.py` (imports `zyntry/data/pqc.py`) |
| `finetune.eval_command` | `python -m zyntry.eval.score ...` |
| `finetune.eval_data` | `zyntry/eval/cases` plus the Hub eval set |

## Honesty rules

- No number is published until it comes out of `zyntry.eval.score`.
- Losses are published next to wins.
- No claims about speed, memory, or generalization that were not measured.
