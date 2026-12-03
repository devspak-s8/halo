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
artifacts against sealed `unittest` suites. Each training row comes from the
Zyntry Verdict courtroom loop: the broken artifact, the exact failing-test
evidence, and a fix that passes the sealed suite. The model returns corrected
files rather than a patch, so evaluation needs no patch tool and no network.
The same command scores the base model and the adapter on held-out seeds, and
reports pass rate with Wilson intervals. This is a skeleton: the generator,
validator and harness run end to end; the model and numbers are pending.

## Result

No measured numbers yet. `result.baseline` and `result.value` in the manifest
are `null` until the base model and the adapter are scored with the same
command on the held-out eval set, three seeds.

## How to reproduce

```bash
# the one command from run.command in submission.yaml
python -m zyntry.eval.score --cases zyntry/eval/cases --model hf \
  --model-id Qwen/Qwen3-4B-Instruct-2507 --seeds 0 1 2
```

The adapter is scored with the same command plus
`--adapter-id <finetune.checkpoint>`. GPUs: one. GPU type and minutes: not yet
measured, so `run.hardware` is empty and `run.minutes` is `null`.

## What it builds on

Nothing yet. Halo (`whitecircle/halo`) is the training framework. The fixer
data, generator and evaluation are ours.

## Limits

Skeleton stage. One template family (HS256 token verification) is implemented.
The model is not trained yet. No benchmark numbers exist. Generalization
beyond Python `unittest` repair is untested. No speed or memory claims are
made.

## Acknowledgment

Not filled yet: the Competition Terms have not been read in full.

- Rules read and accepted by: TBD
