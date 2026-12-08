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

The core set has two families:

- `token_auth`: repair an HS256 verifier that skips a security check.
- `pqc_migration`: migrate RSA, ECDSA, Ed25519 or X25519 code to ML-DSA-65
  (FIPS 204) or ML-KEM-768 (FIPS 203) using the real `cryptography` 50.0.1
  package already in the Halo image.

The PQC sealed tests check functional round-trip, tampered input, wrong key,
algorithm confusion, rejection of a legacy signature or ciphertext, the
post-quantum key type, and that the old primitive is gone.

The v2, v3 and v4 adapters also cover a separate 38-case security hardening
track. It is not part of the official 20-case score. The six controls map to
current breach patterns:

- `oauth_validation`: algorithm allowlist, signature, issuer, audience,
  expiry, not-before, and revocation by `jti`.
- `device_code_policy`: client allowlist, tenant and IP blocks, risk ceiling,
  MFA, managed and compliant device, and scopes.
- `jwks_rotation`: refresh on an unknown `kid`, retired-key rejection,
  expiry, signature, and algorithm.
- `dpop_binding`: proof signature, `htm`, `htu`, `iat`, replay, `ath`, and
  `cnf.jkt` binding.
- `sbom_policy`: `==` pins, lockfile match, denylist, allowlist, and duplicate
  conflict detection.
- `edge_patch`: numeric version order, introduced and fixed ranges, KEV
  priority, and unknown versions.

The v3 and v4 adapters also cover three renamed challenge sets. They use a
separate generator with six families: class-based OAuth, RSA JWT, ECDSA JWKS,
multi-file PQC, SBOM requirements, and edge semver. The point is to test whether
the Fixer follows new module and class names, multi-file boundaries, and fresh
fixtures, not only the seed range it trained on. Challenge A exposed the gap:
v2 passed the official and fresh sets at 20/20, then passed 7/20 on A, below the
base model's 9/20.

## Result

Measured on one Modal H100 with the public Halo 1.3.0 image, on 20 held-out
cases (seeds 9000-9019), greedy decoding, max 1536 new tokens, three repeats:

| Model | Passed | Pass rate | Wilson 95% |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | 0.45 | 0.258 to 0.658 |
| Fixer core adapter, checkpoint-60, 1,000 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v1, checkpoint-120, 2,200 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v2, checkpoint-135, 2,440 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v3, checkpoint-141, 2,560 rows | 20/20 | 1.00 | 0.839 to 1.000 |
| Combined v4, checkpoint-150, 2,680 rows | 20/20 | 1.00 | 0.839 to 1.000 |

Per family for the v4 adapter: `token_auth` 10/10 and `pqc_migration` 10/10.
The base model passes 7/10 and 2/10. The base model hallucinates the exact
`cryptography` 50.0.1 APIs. The adapter fixes the factory calls, imports, key
serialization, ECDSA path and expiry check.

The 20/20 is on held-out seeds but the same template families as training. It
is not proof of general code migration. Fresh 20-case sets with seeds
10000-10019 and 11000-11019, generated the same way, also pass 20/20 on all
three repeats with the v2, v3 and v4 adapters. The base model passes 9/20 on the
official set and 9/20 on the second fresh set.

The separate 38-case hardening suite, one case per bug variant, seed 0:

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
`no_typ_check`). The 1,200-row sweep selected a subfamily by seed modulo 6 and
a bug by seed modulo the bug count. With 8 bugs in each of those two families,
both moduli are even, so only even bug indices were generated. Four
device-code variants and four DPoP variants were missing from training. The v2
dataset adds 240 rows for those eight variants, and v2 passes all 38.

The harness checks are `mock:reference` 38/38 and `mock:broken` 0/38. Those are
harness checks, not model results.

The separate challenge sets, 20 cases each, one seed:

| Model | Challenge A | Challenge B | Challenge C |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | not run | not run |
| Combined v2, checkpoint-135, 2,440 rows | 7/20 | not run | not run |
| Combined v3, checkpoint-141, 2,560 rows | 20/20 (trained) | 16/20 | 17/20 |
| Combined v4, checkpoint-150, 2,680 rows | 20/20 (trained) | 20/20 (trained) | 19/20 (held out) |

The v2 result on challenge A is the narrow-evaluation gap. The v3 adapter
trained on challenge A and passed it, but still missed cases on the renamed B
and C sets. Its failures were concentrated in the multi-file PQC cases and the
edge version case. The v4 adapter trains on A and B and passes both at 20/20.
On the held-out C set it passes 19/20. The one miss is the unauthenticated
multi-file PQC unpack path: a tampered ciphertext fails on decoding rather than
on authentication. The challenge sets are public, so they are benchmarks, not
secret holdouts.

The published v4 adapter was re-scored from its Hugging Face repository with the
same command and three seeds: 20/20 on seeds 0, 1 and 2, 60/60 pooled. The
repository's LFS SHA-256 matches the measured file.

## How to reproduce

```bash
# the one command from run.command in submission.yaml
python -m zyntry.eval.score --cases zyntry/eval/cases --model hf \
  --model-id Qwen/Qwen3-4B-Instruct-2507 \
  --adapter-id devspak-s8/halo-fixer-qwen3-4b-lora \
  --max-new-tokens 1536 --seeds 0 1 2
```

Drop `--adapter-id` to score the base model: 9/20. Hardware: one H100.
The 3 repeats are deterministic, so the interval is over the 20 cases in one
run, not over the repeats.

Training is reproducible from the public dataset. Download the 2,680-row file
to the path the v4 recipe expects, then launch the Halo config:

```bash
python -c "from huggingface_hub import hf_hub_download; hf_hub_download('devspak-s8/halo-fixer-dataset', 'train_hardened_v4.jsonl', repo_type='dataset', local_dir='zyntry/data/generated')"
halo launch sft zyntry/train/qwen3-4b-fixer-hardened-v4.yaml --report_to=none
```

The challenge sets are generated by `zyntry/data/generate_challenge.py`,
`zyntry/data/generate_challenge_b.py`, and
`zyntry/data/generate_challenge_c.py`. The sealed cases are in
`zyntry/eval/challenge_cases*` and in the dataset repository under `eval/`.

Public artefacts:

- Adapter: https://huggingface.co/devspak-s8/halo-fixer-qwen3-4b-lora
- Dataset: https://huggingface.co/datasets/devspak-s8/halo-fixer-dataset
- Writeup: https://huggingface.co/spaces/devspak-s8/halo-fixer-writeup

## Training

V2 combined adapter:

- LoRA r=64, alpha=128, 132,120,576 trainable parameters (3.18% of 4.15B).
- 2,440 rows: 1,000 core, 1,200 hardening sweep, 240 coverage supplement.
- 135 optimizer steps, 3 epochs, 4096-token packing.
- 781.1s on one Modal H100.
- Final train loss 0.01501.
- Checkpoint-135.

V3 combined adapter:

- 2,560 rows: the v2 mix plus 120 rows from challenge A.
- 141 optimizer steps, 3 epochs, 4096-token packing.
- 794s on one Modal H100.
- Final train loss 0.01582.
- Checkpoint-141.

V4 combined adapter:

- 2,680 rows: the v2 mix plus 120 rows from challenge A and 120 rows from
  challenge B.
- 150 optimizer steps, 3 epochs, 4096-token packing.
- 1142s on one Modal H100.
- Final train loss 0.01519.
- Checkpoint-150.

Core adapter, checkpoint-60:

- 1,000 rows, 60 optimizer steps, 3 epochs, 311 packed examples.
- 459.3s on one Modal H100.
- Final average train loss 0.03417; final step loss 2.819e-05.
- Checkpoint-60.

## What it builds on

Halo (`whitecircle/halo`) is the training framework. The fixer data, generator,
hardening track and evaluation are ours. The PQC targets are the NIST standards
FIPS 203 and FIPS 204; the `cryptography` package implements them.

## Third-party materials

- `Qwen/Qwen3-4B-Instruct-2507` (Apache-2.0), base model.
- White Circle Halo 1.3.0, training image, harness, and submission pipeline.
- `cryptography` 50.0.1, post-quantum APIs in the Halo image.
- NIST FIPS 203 (ML-KEM-768) and FIPS 204 (ML-DSA-65), algorithm standards.

## Platforms used

- **Modal:** one H100 for the 1142s v4 SFT and every evaluation, including the
  38-case hardening suite, the three challenge sets, and a re-score of the
  published Hugging Face adapter. Metered cost $50.52; billed cost $0.00 under
  credits.
- **White Circle:** Halo 1.3.0 image, competition harness, and submission
  pipeline.
- **Hugging Face:** hosted the public adapter, dataset, and writeup Space.
- **GitHub:** hosted the public fork `devspak-s8/halo`, branch `work`, and the
  private working repo.
- **X:** final competition post at
  https://x.com/aos_tsx/status/2130038656224084324.

## Limits

The held-out core cases use the same template families as training. The sealed
tests check functional behavior, not side channels, key management, protocol
design or supply chain. The 20/20 on two fresh sets is encouraging but still
template-generated. The three challenge sets are also template-generated. They
test whether the Fixer follows renamed modules, class methods, multi-file
boundaries and fresh fixtures; they do not test arbitrary Python or new
libraries. On the third renamed set, held out from v4, the adapter passes 19/20.
The miss is a multi-file ML-KEM unpack path that returns unauthenticated
plaintext; a tampered ciphertext fails on decoding rather than on
authentication. That is an open security property and a real limit. The 38 hardening cases are also template-generated and test
the named controls and API use, not real deployments. The hardening tests do not
check timing side channels, key custody, hardware roots of trust, network
policy enforcement, or incident response. The OAuth, JWKS and DPoP cases use
Ed25519 fixtures; they do not cover RSA, ECDSA, or every parsing edge. The
device-code case is a policy function, not an Entra ID Conditional Access
deployment. The SBOM case checks a requirements file and a lock mapping, not a
full dependency graph or build provenance. The edge-patch case compares version
strings and advisory ranges, not live asset inventory or vendor backports.
Generalization to real-world code is not established. No speed or memory claims
beyond the measured training run.

## Acknowledgment

Rules read and accepted by: Sulayman Apatira (@devspak-s8)
