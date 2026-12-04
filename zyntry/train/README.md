# Training

Base model: `Qwen/Qwen3-4B-Instruct-2507`.
Method: SFT with LoRA, base frozen, adapter merged after training.
Seed: 42.
Rows: 1,000 synthetic rows across both families (500 `token_auth`, 500
`pqc_migration`). The full set is uploaded to the Hub, not committed.

## Build the data

```bash
python -m zyntry.data.generate --family both --count 1000 --seed 2000 \
  --out zyntry/data/generated --cases zyntry/data/generated/cases
python -m zyntry.data.validate zyntry/data/generated/train.jsonl
```

Keep training seeds (`2000+`) disjoint from the eval seeds (`9000+`). The
committed sample is only a smoke test:

```bash
python -m zyntry.data.generate --family both --count 8 --seed 1000 \
  --out zyntry/data/samples --cases zyntry/data/samples/cases
python -m zyntry.data.validate zyntry/data/samples/train.jsonl
```

## Credentials

Copy `zyntry/.env.example` to `zyntry/.env` and fill it locally. Never commit
the real file.

- `HF_TOKEN`: downloads the base model and uploads the adapter/dataset.
- `OPENROUTER_API_KEY`, `MISTRAL_API_KEY`: only for model-written rows. The
  current template generator does not call them.
- `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`: only if training on Modal.

## Run

```bash
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  python scripts/training/sft.py zyntry/train/qwen3-4b-fixer-lora.yaml
```

or, on the competition image:

```bash
halo launch sft zyntry/train/qwen3-4b-fixer-lora.yaml
```

Hardware: batch 1 with gradient accumulation 16 keeps the same 16 packed rows
per optimizer step. The official Qwen3-4B LoRA example measures 12.8 GiB peak
at these settings, which fits a 24 GB GPU; at batch 4 the same example peaks
at 25.4 GiB, which does not. We have not measured our own peak yet.

## After training

1. Merge the adapter into the base weights.
2. Upload the merged model and the full dataset to the Hub, both public at
   final.
3. Put the Hub ID in `competition/submission.yaml` under
   `finetune.checkpoint`, and the dataset address under `finetune.dataset`.
4. Score base and adapter with the same command:

```bash
python -m zyntry.eval.score --cases zyntry/eval/cases \
  --model hf --model-id Qwen/Qwen3-4B-Instruct-2507 \
  --adapter-id <hub-id> --max-new-tokens 1536 --seeds 0 1 2
```

No number goes into the writeup until it comes out of this command.
