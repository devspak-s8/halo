# Results

Measured on the public Halo 1.3.0 image on one Modal H100, on the 20 committed
held-out cases (seeds 9000-9019), greedy decoding, max 1536 new tokens, three
repeats. The repeats are deterministic, so the interval is over the 20 cases
in one run, not over independent samples.

## Model results

| Model | Passed | Pass rate | Wilson 95% |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | 0.45 | 0.258 to 0.658 |
| Fixer adapter, checkpoint-60 | 20/20 | 1.00 | 0.839 to 1.000 |

Per family:

| Family | Base | Adapter |
| --- | --- | --- |
| `token_auth` | 7/10 | 10/10 |
| `pqc_migration` | 2/10 | 10/10 |

The base model knows the idea of PQC but hallucinates the exact `cryptography`
50.0.1 APIs: wrong `mldsa` and `mlkem` factory calls, wrong import paths,
generic PEM serialization instead of ML-DSA keys, one ECDSA signature path,
and a missing expiry check. The adapter fixes those failures and does not lose
a base pass.

### Fresh-seed validation

Two extra 20-case sets were generated with the same generator and never used
in training.

- Fresh set A, seeds 10000-10019: the adapter passes **20/20** on all three
  repeats.
- Fresh set B, seeds 11000-11019: the base model passes 9/20 and the adapter
  passes **20/20** on all three repeats.

Mock reference passes 20/20 and mock broken passes 0/20 on both sets. The
adapter's 20/20 holds on three disjoint seed ranges, which suggests it learns
the API patterns rather than overfitting to one seed range. It is still
template-generated data.

## Training

- Model: `Qwen/Qwen3-4B-Instruct-2507`, LoRA r=64, alpha=128.
- Trainable parameters: 132,120,576 (3.18% of 4.15B).
- Steps: 60 optimizer steps, 3 epochs, 311 packed examples.
- Runtime: 459.3s on one H100.
- Final average train loss: 0.03417. Final step loss: 2.819e-05.
- Checkpoint: `/mnt/halo/checkpoints/qwen3-4b-fixer/checkpoint-60` on the
  `halo-runs` Modal volume.

## Cost

- Total metered Modal cost for training, three official evals, and the fresh
  20-case run: $4.12.
- Credits covered $4.08, volumes, network egress allowances, and free storage.
- Billed cost: $0.00.
- The workspace has >$355 in credits; a hard $100 workspace usage cap is set on
  the Modal dashboard to prevent any surprise spend.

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
- 20 fresh eval cases with seeds 10000-10019, generated locally.
- 20 fresh eval cases with seeds 11000-11019, generated locally.
- 1,000-row training set (seeds 2000-2999), published at
  https://huggingface.co/datasets/devspak-s8/halo-fixer-dataset
- PQC sub-families: verdict signing, token signing, hybrid encryption, key
  files.
- Legacy variants: RSA-PSS, ECDSA-P256, Ed25519, RS256, ES256, EdDSA,
  RSA-OAEP, X25519.
- Targets: ML-DSA-65 (FIPS 204) and ML-KEM-768 (FIPS 203), using the real
  `cryptography` 50.0.1 package already in the Halo image.

## Public artefacts

- Adapter: https://huggingface.co/devspak-s8/halo-fixer-qwen3-4b-lora
- Dataset: https://huggingface.co/datasets/devspak-s8/halo-fixer-dataset
- Writeup: https://huggingface.co/spaces/devspak-s8/halo-fixer-writeup
- Code: https://github.com/devspak-s8/halo, branch `work`

## What is not measured

- Side channels, key management, protocol design, certificate chains, or
  supply chain.
- Any security claim about the migrated code beyond the sealed tests.
- Peak GPU memory. Parameter memory was 7.74 GB.
- Generalization to code outside this template set, though 20/20 on two
  fresh 20-case sets is encouraging.
