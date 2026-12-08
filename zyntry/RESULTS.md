# Results

Measured on the public Halo 1.3.0 image on one Modal H100, on the 20 committed
held-out cases (seeds 9000-9019), greedy decoding, max 1536 new tokens, three
repeats. The repeats are deterministic, so the interval is over the 20 cases
in one run, not over independent samples.

## Model results

| Model | Passed | Pass rate | Wilson 95% |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | 0.45 | 0.258 to 0.658 |
| Fixer core adapter, checkpoint-60, 1,000 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v1, checkpoint-120, 2,200 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v2, checkpoint-135, 2,440 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v3, checkpoint-141, 2,560 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v4, checkpoint-150, 2,680 rows | 20/20 | 1.00 | 0.839 to 1.000 |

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

- Fresh set A, seeds 10000-10019: the core adapter, v2 adapter, v3 adapter
  and v4 adapter all pass **20/20** on all three repeats.
- Fresh set B, seeds 11000-11019: the base model passes 9/20 and the core
  adapter, v2 adapter, v3 adapter and v4 adapter all pass **20/20** on all
  three repeats.

Mock reference passes 20/20 and mock broken passes 0/20 on both sets. The v2,
v3 and v4 adapters' 20/20 holds on the official set and both fresh sets, three
disjoint seed ranges, which suggests they learn the API patterns rather than
overfitting to one seed range. It is still template-generated data.

### Published adapter check

The v4 adapter was re-scored from its public Hugging Face repository
(`devspak-s8/halo-fixer-qwen3-4b-lora`) with the same command and three seeds.
It passes **20/20** on seeds 0, 1 and 2, 60/60 pooled. The repository stores
`adapter_model.safetensors` with LFS SHA-256
`5b92b5191c6809688004f48a82355ea001ce5d847e861a1351481d1c0d8f8583`, the same
file that produced the local result.

### Independent challenge set

The official and fresh sets share a generator with training. To test whether
the Fixer learned the repair pattern or the template seed, we built a separate
generator with six renamed families. The full design and the failure analysis
are in `CHALLENGE.md`.

| Model | Challenge A | Challenge B | Challenge C |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | not run | not run |
| Combined v2, checkpoint-135, 2,440 rows | 7/20 | not run | not run |
| Combined v3, checkpoint-141, 2,560 rows | 20/20 (trained) | 16/20 | 17/20 |
| Combined v4, checkpoint-150, 2,680 rows | 20/20 (trained) | 20/20 (trained) | 19/20 (held out) |

The v2 result on challenge A is the narrow-evaluation gap: 20/20 on the official
set and 7/20 on a renamed set, below the base model. The v3 adapter trained on
challenge A and passed it, but still missed cases on the renamed B and C sets.
The v3 failures were concentrated in the multi-file PQC cases and the edge
version case. v4 trains on A and B and passes both at 20/20. On the held-out C
set it passes 19/20; the one miss is the same unauthenticated `multifile_pqc`
unpack path. The challenge sets are public, so they are benchmarks, not secret
holdouts.

## Security hardening track

This is a separate 38-case suite, one case per bug variant, covering six
current-risk controls: OAuth token validation and revocation, device-code
policy, JWKS rotation, DPoP binding, SBOM pinning, and edge patch assessment.
It is not part of the official 20-case score.

| Model | Passed | Wilson 95% |
| --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/38 | 0.130 to 0.392 |
| Fixer core adapter, checkpoint-60 | 11/38 | 0.170 to 0.448 |
| Combined v1, checkpoint-120, 2,200 rows | 32/38 | 0.696 to 0.926 |
| Combined v2, checkpoint-135, 2,440 rows | 38/38 | 0.908 to 1.000 |
| Combined v3, checkpoint-141, 2,560 rows | 38/38 | 0.908 to 1.000 |
| Combined v4, checkpoint-150, 2,680 rows | 38/38 | 0.908 to 1.000 |

The v1 six failures were three device-code cases (`skip_client`,
`skip_compliant`, `skip_mfa`) and three DPoP cases (`no_ath`, `no_iat`,
`no_typ_check`). The 1,200-row sweep selected a subfamily by seed modulo 6 and a
bug by seed modulo the bug count. With 8 bugs in each of those two families,
both moduli are even, so only even bug indices were generated. Four
device-code variants and four DPoP variants were missing from training. The v2
dataset adds 240 rows for those eight variants; v2 passes all 38.

The harness checks are `mock:reference` 38/38 and `mock:broken` 0/38. Those are
harness checks, not model results.

## Training

### Core adapter, checkpoint-60

- Model: `Qwen/Qwen3-4B-Instruct-2507`, LoRA r=64, alpha=128.
- Trainable parameters: 132,120,576 (3.18% of 4.15B).
- Steps: 60 optimizer steps, 3 epochs, 311 packed examples.
- Runtime: 459.3s on one H100.
- Final average train loss: 0.03417. Final step loss: 2.819e-05.
- Checkpoint: `/mnt/halo/checkpoints/qwen3-4b-fixer/checkpoint-60` on the
  `halo-runs` Modal volume.

### Combined v2, checkpoint-135

- Data: 2,440 rows. 1,000 core rows, 1,200 hardening sweep rows, and 240
  supplement rows for the eight variants the sweep missed.
- LoRA r=64, alpha=128, 4096-token packing, 3 epochs.
- Steps: 135 optimizer steps.
- Runtime: 781.1s on one H100.
- Final train loss: 0.01501.
- Checkpoint: `/mnt/halo/checkpoints/qwen3-4b-fixer-hardened-v2/checkpoint-135`
  on the `halo-runs` Modal volume.
- Published adapter SHA-256:
  `3a2e5e54f805f099ed47210758d212d61b42d0a093d5e5343262df02be8656a7`.

### Combined v3, checkpoint-141

- Data: 2,560 rows. The v2 mix plus challenge set A repeated six times, for 120
  extra rows.
- LoRA r=64, alpha=128, 4096-token packing, 3 epochs.
- Steps: 141 optimizer steps.
- Runtime: 794s on one H100.
- Final train loss: 0.01582.
- Checkpoint: `/mnt/halo/checkpoints/qwen3-4b-fixer-hardened-v3/checkpoint-141`
  on the `halo-runs` Modal volume.
- Adapter SHA-256:
  `6865afdb11765567ef84d5acc22382c5cb170f5e4acd2aef51d9e4b3f19b5027`.

### Combined v4, checkpoint-150

- Data: 2,680 rows. The v2 mix plus 120 rows from challenge A and 120 rows
  from challenge B.
- LoRA r=64, alpha=128, 4096-token packing, 3 epochs.
- Steps: 150 optimizer steps.
- Runtime: 1142s on one H100.
- Final train loss: 0.01519.
- Checkpoint: `/mnt/halo/checkpoints/qwen3-4b-fixer-hardened-v4/checkpoint-150`
  on the `halo-runs` Modal volume.
- Adapter SHA-256:
  `5b92b5191c6809688004f48a82355ea001ce5d847e861a1351481d1c0d8f8583`.

## Cost

- Metered Modal cost through v4 training and every eval, including the published
  adapter check: $50.52.
  - Ephemeral apps: $50.33.
  - Volumes: $0.16.
  - Network egress: $0.03.
- Credits covered the full $50.52; billed cost is $0.00.
- The workspace has >$355 in credits; a hard $100 workspace usage cap is set on
  the Modal dashboard to prevent any surprise spend. The measured cost is well
  under the cap.

## Harness check (not a model result)

| Check | Result |
| --- | --- |
| Mock reference fixes, core | 20/20 sealed cases pass |
| Mock broken artifacts, core | 0/20 sealed cases pass |
| Mock reference fixes, hardening | 38/38 sealed cases pass |
| Mock broken artifacts, hardening | 0/38 sealed cases pass |
| Mock reference fixes, challenge A/B/C | 20/20 on each set |
| Mock broken artifacts, challenge C | 0/20 sealed cases pass |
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
- 1,000-row core training set (seeds 2000-2999), published at
  https://huggingface.co/datasets/devspak-s8/halo-fixer-dataset
- 1,200-row security hardening sweep (seeds 40000-41199) plus a 240-row
  coverage supplement (seeds 80000+), for a 2,440-row v2 training set. The
  supplement adds the eight bug variants the sweep missed.
- 2,560-row v3 training set: the v2 mix plus 120 rows from challenge A.
- 2,680-row v4 training set: the v2 mix plus 120 rows from challenge A and 120
  rows from challenge B.
- 38 held-out hardening cases, one per bug variant, seeds 60000-605xx.
- 20 challenge A cases, seeds 71000-715xx.
- 20 challenge B cases, seeds 72000-725xx.
- 20 challenge C cases, seeds 73000-735xx.
- PQC sub-families: verdict signing, token signing, hybrid encryption, key
  files.
- Legacy variants: RSA-PSS, ECDSA-P256, Ed25519, RS256, ES256, EdDSA,
  RSA-OAEP, X25519.
- Targets: ML-DSA-65 (FIPS 204) and ML-KEM-768 (FIPS 203), using the real
  `cryptography` 50.0.1 package already in the Halo image.

## Public artefacts

- Adapter, default branch is the v4 combined adapter:
  https://huggingface.co/devspak-s8/halo-fixer-qwen3-4b-lora
- Dataset, v4 file plus the v3, v2 and earlier core files, the hardening cases,
  and the three challenge sets:
  https://huggingface.co/datasets/devspak-s8/halo-fixer-dataset
- Writeup: https://huggingface.co/spaces/devspak-s8/halo-fixer-writeup
- Code: https://github.com/devspak-s8/halo, branch `work`

## What is not measured

- Side channels, key management, protocol design, certificate chains, or
  supply chain.
- Any security claim about the migrated code beyond the sealed tests.
- The hardening cases are template-generated and do not test timing side
  channels, key custody, hardware roots of trust, network policy enforcement,
  or incident response.
- The OAuth, JWKS and DPoP cases use Ed25519 fixtures; they do not cover RSA,
  ECDSA, or every parsing edge.
- The device-code case is a policy function, not an Entra ID deployment. The
  SBOM case is a requirements and lock mapping, not a full dependency graph.
  The edge-patch case is version and advisory logic, not asset inventory.
- Peak GPU memory. Parameter memory was 7.74 GB.
- Generalization to code outside this template set, though 20/20 on two
  fresh 20-case sets is encouraging.
- Perfect transfer to the third renamed set. v4 passes 19/20 on held-out
  challenge C. The miss is a multi-file ML-KEM unpack path that returns
  unauthenticated plaintext.
