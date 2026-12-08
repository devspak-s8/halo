# Independent challenge set

The official 20 cases and the two fresh sets come from the same generator as
training. They share its module names, class names, fixture shapes and bug
families. A high score there is evidence that the Fixer learned those templates.
It is not evidence that it learned the repair pattern.

This directory adds a third generator with six new case families. The cases use
different code shapes, different module and class names, different fixture
values, and in several cases different libraries. The sealed tests are still
the same kind of executable check: a broken artifact, the failing test output,
and a reference fix that passes.

## Families

| Family | Shape | Bugs |
| --- | --- | --- |
| `class_oauth` | class-based OAuth access-token verifier | missing audience, issuer, not-before, revocation |
| `rsa_jwt` | module-level RS256 verifier | skipped algorithm, audience, expiry, signature |
| `ecdsa_jwks` | ECDSA P-256 JWKS key registry | skipped algorithm, refresh, active key, signature |
| `multifile_pqc` | three-module ML-KEM envelope | legacy RSA, no AEAD, stale length check, missing algorithm constant |
| `sbom_requirements` | requirements and lock policy | unpinned dependency, hash mismatch |
| `edge_semver` | version and advisory range | string compare, prerelease ordering |

Each family has at least two bug variants. Every case has a reference fix and a
sealed unittest suite. The reference fix passes and the broken artifact fails.

## Sets

- **A**, seeds 71000-715xx, 20 cases. Held out from v2. Used in v3 and v4
  training.
- **B**, seeds 72000-725xx, 20 cases. The same six families with renamed
  modules, classes and functions, plus fresh fixture values. Held out from v3.
  Used in v4 training.
- **C**, seeds 73000-735xx, 20 cases. A second rename and fresh fixtures. Held
  out from v3 and v4.

A and B are not independent of the models that trained on them. The table below
marks trained sets. The only held-out claims are the cells marked held out.

## Harness checks

| Check | A | B | C |
| --- | --- | --- | --- |
| Mock reference | 20/20 | 20/20 | 20/20 |
| Mock broken | 0/20 | 0/20 | 0/20 |

The mock reference returns the stored reference fix, so it proves the sealed
suite is satisfiable. The mock broken returns the original artifact, so it
proves the sealed suite detects the planted bug. These are harness checks, not
model results.

A case that exceeds the 60-second sealed-test budget is reported as a failure
with `sealed tests timed out after 60s`. The suite continues to the next case.
Before this change, a timeout raised out of the case and could hide the rest of
the run.

## Results

| Model | A | B | C |
| --- | --- | --- | --- |
| Base Qwen3-4B-Instruct-2507 | 9/20 | not run | not run |
| Combined v2, checkpoint-135, 2,440 rows | 7/20 | not run | not run |
| Combined v3, checkpoint-141, 2,560 rows | 20/20 (trained) | 16/20 | 17/20 |
| Combined v4, checkpoint-150, 2,680 rows | 20/20 (trained) | 20/20 (trained) | 19/20 (held out) |

The v2 result on A is the reason this set exists. The 2,440-row adapter passed
the official and both fresh core sets at 20/20, then passed 7/20 on A, below the
base model's 9/20. The official score had measured the seed range, not the
repair skill.

The v3 result shows the limit of training on one variant. v3 trained on A and
passed A at 20/20. It then passed 16/20 on the renamed B and 17/20 on the renamed
C. The failures were concentrated in the multi-file PQC cases and the edge
version case.

v4 trains on A and B and holds out C. The C cell is the test of whether a third
rename transfers. v4 passes A and B at 20/20 and C at 19/20. The one held-out
miss is `multifile_pqc-no_aead`, the same security property v3 missed.

## Failure analysis

The v3 failures on B were:

- `multifile_pqc-no_aead`: the unpack path returned unauthenticated plaintext,
  so a tampered ciphertext decoded to garbage instead of failing.
- `multifile_pqc-service_alg`: the pack path used an `ALGORITHM` name that was
  not defined in the renamed module.
- `multifile_pqc-service_length`: the pack path kept an RSA ciphertext length
  check that does not apply to ML-KEM.
- `edge_semver-string_compare`: the version comparison timed out after 60
  seconds.

The v3 failures on C were:

- `ecdsa_jwks-skip_signature`: the verifier called
  `cryptography.hazmat.primitives.asymmetric.utils.encode_int`, which does not
  exist. The correct path is `encode_dss_signature`.
- `edge_semver-string_compare`: prerelease ordering and the introduced range
  were wrong.
- `multifile_pqc-no_aead`: the same unauthenticated unpack path as B.

The v4 failure on C was:

- `multifile_pqc-no_aead`: the unpack path still returns unauthenticated
  plaintext. A tampered ciphertext fails with `UnicodeDecodeError` instead of an
  authentication failure.

The pattern is consistent with copying the visible code shape and missing the
security property when the names change. The Fixer knows the A reference code.
v4 recovers the ML-KEM envelope shape, the algorithm constant, and the ECDSA
helper, and it fixes the edge version ordering. It still does not re-derive the
AEAD requirement on the third rename.

## What this shows and what it does not

It shows that the original narrow evaluation was too narrow. A 20/20 on the
official set can coexist with a below-base score on a renamed set. It also shows
that adding one renamed set to training is not enough to claim transfer: v3
passed the set it trained on and still missed cases on the next rename. v4
trained on two renamed sets and reached 19/20 on the third, which is better than
v3's 17/20 but still not 20/20. The remaining miss is a security property, not a
parsing edge.

It does not prove general code repair. The challenge sets are still generated
from six templates. They test whether the Fixer can follow renamed modules,
class methods, multi-file boundaries, and fresh fixtures. They do not test
arbitrary Python, new libraries, timing side channels, key custody, or protocol
design. The sealed tests are public, so these sets are benchmarks, not secret
holdouts.

## Commands

Generate A, B and C:

```powershell
python -m zyntry.data.generate_challenge
python -m zyntry.data.generate_challenge_b
python -m zyntry.data.generate_challenge_c
```

Score the harness with the deterministic mocks:

```powershell
python -m zyntry.eval.score --cases zyntry/eval/challenge_cases --model mock:reference
python -m zyntry.eval.score --cases zyntry/eval/challenge_cases --model mock:broken
```

Score a checkpoint on a challenge set on Modal:

```powershell
modal run zyntry/train/modal_eval.py::evaluate_suite \
  --adapter /mnt/halo/checkpoints/qwen3-4b-fixer-hardened-v4/checkpoint-150 \
  --suites challenge-c \
  --seeds "0" \
  --max-new-tokens 1536 \
  --tag-prefix v4-
```
