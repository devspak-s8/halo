# Security hardening cases

This is an executable hardening track for the Fixer. It is separate from the
official 20-case token_auth and PQC eval. Each case is a small Python module
with one planted security bug and a sealed unittest suite. The model sees the
broken module and the failing test output; it must return the corrected module
without editing the tests.

The track covers six controls that map to the 2025-2026 breach pattern:
identity and token abuse, third-party OAuth grants, edge exploitation,
supply-chain pinning, and session binding. It is a code-repair benchmark, not
a security product. The sealed tests check functional behavior, not side
channels, key custody, or protocol design.

## Controls

1. `oauth_validation`: access-token verifier. Enforces an algorithm allowlist,
   signature, issuer, audience, expiry, not-before, and revocation by `jti`.
2. `device_code_policy`: device-code request policy. Enforces a client
   allowlist, tenant and IP blocks, risk ceiling, MFA, managed and compliant
   device requirements, and a scope allowlist.
3. `jwks_rotation`: key store. Refreshes on an unknown `kid`, rejects retired
   keys, verifies the signature, checks expiry, and rejects `alg=none`.
4. `dpop_binding`: DPoP proof verifier. Checks the proof type and signature,
   `htm` and `htu`, `iat`, replay by `jti`, the access-token hash (`ath`), and
   the `cnf.jkt` thumbprint binding.
5. `sbom_policy`: dependency policy. Requires `==` pins, a matching lockfile,
   a denylist check, an allowlist check, and duplicate-version conflict
   detection.
6. `edge_patch`: patch assessment. Uses numeric version comparison, honors
   introduced and fixed ranges, marks KEV advisories critical, and returns
   `unknown` for unparseable versions.

## Why these controls

The 2026 Verizon DBIR puts software vulnerability exploitation at 31% of
breaches, above stolen passwords as the top initial-access vector. The 2026
IBM Cost of a Data Breach report puts the global average at $4.99M, with a 56%
increase in AI-driven attacks. The Cloud Security Alliance documented OAuth
device-code phishing against 340+ Microsoft 365 organizations, where the victim
completes MFA on real infrastructure and the attacker receives a refresh token.
The 2025 Salesloft Drift and 2026 Klue incidents show stolen OAuth tokens
moving through trusted integrations into hundreds of customer tenants. The
Ivanti Connect Secure CVE-2026-104935 is a current edge authentication bypass
with in-memory command execution.

PQC migration addresses a different, long-horizon risk. It would not have
stopped any of the incidents above. The hardening track addresses the current
code-level failure modes directly.

## Measured harness results

The harness has one case per bug variant, 38 cases total:

- `mock:reference`: 38/38
- `mock:broken`: 0/38

The reference result proves every sealed suite is satisfiable and that the
reference fix is correct. The broken result proves every planted bug is
detected. These are harness checks, not model results.

## Model results

The suite has 38 held-out cases, one per bug variant, seed 0, greedy decoding,
max 2048 new tokens. One model generation is enough because the greedy repeats
are deterministic.

| Model | Passed | Wilson 95% |
| --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/38 | 0.130 to 0.392 |
| Core adapter, checkpoint-60 | 11/38 | 0.170 to 0.448 |
| Combined v1, checkpoint-120, 2,200 rows | 32/38 | 0.696 to 0.926 |
| Combined v2, checkpoint-135, 2,440 rows | 38/38 | 0.908 to 1.000 |
| Combined v3, checkpoint-141, 2,560 rows | 38/38 | 0.908 to 1.000 |
| Combined v4, checkpoint-150, 2,680 rows | 38/38 | 0.908 to 1.000 |

The v1 six failures were `device_code_policy` `skip_client`, `skip_compliant`
and `skip_mfa`, and `dpop_binding` `no_ath`, `no_iat` and `no_typ_check`. The
cause was a coverage bug in the 1,200-row sweep: the subfamily is selected by
seed modulo 6 and the bug by seed modulo the bug count. With 8 device-code bugs
and 8 DPoP bugs, the two moduli are both even, so only even bug indices were
ever generated. Four device-code variants and four DPoP variants were missing
from training. The v2 dataset adds 240 rows for those eight variants, and v2
passes all 38.

The v2, v3 and v4 adapters also pass the 20 official core cases at 20/20. The
fresh core sets are reported in `RESULTS.md`. The independent challenge sets
are reported in `CHALLENGE.md`.

## Layout

- `zyntry/data/hardening/`: the six case generators and the shared case builder.
- `zyntry/data/generate_hardening_eval.py`: writes the held-out 38-case suite.
- `zyntry/eval/hardening_cases/`: the sealed eval cases, one per bug variant.
- `zyntry/data/generated/hardening/`: 1,200 training rows, seeds 40000-41199.
- `zyntry/data/generate_hardening_supplement.py`: fills the eight variants the
  sweep missed, 240 rows, seeds 80000+.
- `zyntry/data/generated/hardening_supplement/`: the 240 supplement rows and
  their case JSON files.
- `zyntry/data/generated/train_hardened.jsonl`: 2,200 rows, the v1 mix.
- `zyntry/data/generated/train_hardened_v2.jsonl`: 2,440 rows, the v2 mix.
- `zyntry/data/generated/train_hardened_v3.jsonl`: 2,560 rows, the v3 mix.
- `zyntry/data/generated/train_hardened_v4.jsonl`: 2,680 rows, the v4 mix.
- `zyntry/train/qwen3-4b-fixer-hardened.yaml`: v1 SFT recipe.
- `zyntry/train/qwen3-4b-fixer-hardened-v2.yaml`: v2 SFT recipe.
- `zyntry/train/qwen3-4b-fixer-hardened-v3.yaml`: v3 SFT recipe.
- `zyntry/train/qwen3-4b-fixer-hardened-v4.yaml`: v4 SFT recipe.
- `zyntry/train/modal_sft_hardened.py`: v1 Modal launcher.
- `zyntry/train/modal_sft_hardened_v2.py`: v2 Modal launcher.
- `zyntry/train/modal_sft_hardened_v3.py`: v3 Modal launcher.
- `zyntry/train/modal_sft_hardened_v4.py`: v4 Modal launcher.
- `zyntry/train/modal_eval.py`: evaluator with the `hardening` and challenge suites.
- `zyntry/CHALLENGE.md`: the independent challenge sets and their results.

## Commands

Generate a small smoke set:

```powershell
python -m zyntry.data.generate --count 12 --seed 12000 \
  --family security_hardening \
  --out zyntry/data/generated/hardening_smoke \
  --cases zyntry/data/generated/hardening_smoke/cases
```

Generate the coverage supplement for the eight missed variants:

```powershell
python -m zyntry.data.generate_hardening_supplement
```

Generate the held-out 38-case suite:

```powershell
python -m zyntry.data.generate_hardening_eval
```

Score the harness with the deterministic mocks:

```powershell
python -m zyntry.eval.score --cases zyntry/eval/hardening_cases --model mock:reference
python -m zyntry.eval.score --cases zyntry/eval/hardening_cases --model mock:broken
```

Train the v4 combined adapter on Modal:

```powershell
modal run zyntry/train/modal_sft_hardened_v4.py
```

Evaluate a checkpoint on the hardening suite:

```powershell
modal run zyntry/train/modal_eval.py::evaluate_suite \
  --adapter /mnt/halo/checkpoints/qwen3-4b-fixer-hardened-v4/checkpoint-150 \
  --suites hardening \
  --seeds "0" \
  --max-new-tokens 1536 \
  --tag-prefix v4-
```

## Limits

- The cases are template-generated. They test the named controls and API use,
  not real deployments.
- The sealed tests do not check timing side channels, key custody, hardware
  roots of trust, network policy enforcement, or incident response.
- The OAuth and DPoP cases use Ed25519 for compact test fixtures. The controls
  are algorithm-agnostic, but the tests do not cover RSA, ECDSA, or JWKS
  parsing edge cases.
- The device-code case is a policy function, not an Entra ID Conditional
  Access deployment.
- The SBOM case checks a requirements file and a lock mapping, not a full
  dependency graph or build provenance.
- The edge-patch case compares version strings and advisory ranges, not live
  asset inventory or vendor backports.
