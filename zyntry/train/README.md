# Training

Base model: `Qwen/Qwen3-4B-Instruct-2507`.
Method: SFT with LoRA, base frozen, adapter merged after training.
Seed: 42.

## Build the data

```bash
python -m zyntry.data.generate --count 3 --seed 1000 \
  --out zyntry/data/samples --cases zyntry/data/samples/cases
python -m zyntry.data.validate zyntry/data/samples/train.jsonl
```

The full training set is generated in the same way with a disjoint seed range
and more template families. Generated datasets are uploaded to the Hub, not
committed to this repository.

## Run

```bash
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  python scripts/training/sft.py zyntry/train/qwen3-4b-fixer-lora.yaml
```

or, on the competition image:

```bash
halo launch sft zyntry/train/qwen3-4b-fixer-lora.yaml
```

Hardware: one 24 GB GPU is enough at the settings above. Peak memory is not
yet measured on our hardware, so the config keeps the 25.4 GiB figure from the
Qwen3 example untrusted until we measure it.

## After training

1. Merge the adapter into the base weights.
2. Upload the merged model to the Hub.
3. Put the Hub ID in `competition/submission.yaml` under `finetune.checkpoint`.
4. Score base and adapter with the same command:

```bash
python -m zyntry.eval.score --cases zyntry/eval/cases \
  --model hf --model-id Qwen/Qwen3-4B-Instruct-2507 \
  --adapter-id <hub-id> --seeds 0 1 2
```

No number goes into the writeup until it comes out of this command.
