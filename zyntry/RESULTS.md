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

- Fresh set A, seeds 10000-10019: the core adapter and the v2 adapter both
  pass **20/20** on all three repeats.
- Fresh set B, seeds 11000-11019: the base model passes 9/20 and the core
  adapter and v2 adapter both pass **20/20** on all three repeats.

Mock reference passes 20/20 and mock broken passes 0/20 on both sets. The v2
adapter's 20/20 holds on the official set and both fresh sets, three disjoint
seed ranges, which suggests it learns the API patterns rather than overfitting
to one seed range. It is still template-generated data.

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

## Cost

- Metered Modal cost through the v2 hardening, official, fresh, and published
  adapter evaluations: $27.82.
  - Ephemeral apps: $27.69.
  - Volumes: $0.11.
  - Network egress: $0.02.
- Credits covered the full $27.82; billed cost is $0.00.
- The workspace has >$355 in credits; a hard $100 workspace usage cap is set on
  the Modal dashboard to prevent any surprise spend. The measured cost is well
  under the cap.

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
- 1,000-row core training set (seeds 2000-2999), published at
  https://huggingface.co/datasets/devspak-s8/halo-fixer-dataset
- 1,200-row security hardening sweep (seeds 40000-41199) plus a 240-row
  coverage supplement (seeds 80000+), for a 2,440-row v2 training set. The
  supplement adds the eight bug variants the sweep missed.
- 38 held-out hardening cases, one per bug variant, seeds 60000-605xx.
- PQC sub-families: verdict signing, token signing, hybrid encryption, key
  files.
- Legacy variants: RSA-PSS, ECDSA-P256, Ed25519, RS256, ES256, EdDSA,
  RSA-OAEP, X25519.
- Targets: ML-DSA-65 (FIPS 204) and ML-KEM-768 (FIPS 203), using the real
  `cryptography` 50.0.1 package already in the Halo image.

## Public artefacts

- Adapter, default branch is the v2 combined adapter:
  https://huggingface.co/devspak-s8/halo-fixer-qwen3-4b-lora
- Dataset, v2 file plus the earlier core file:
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
