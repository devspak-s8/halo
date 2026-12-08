"""Shared builder for the independent challenge cases.

The challenge cases use the same prompt and sealed-test contract as the
training and hardening cases, but they deliberately use code shapes and
algorithms that do not appear in the training set.  The builder accepts
multiple files so the model has to return every changed file.
"""

from __future__ import annotations

import difflib
import hashlib
import json

from zyntry.common import SYSTEM, USER_TEMPLATE, render_files, run_sealed_tests, truncate

FAMILY = "challenge"


def _diff(files: dict[str, str], reference_files: dict[str, str]) -> str:
    chunks = []
    for name in sorted(set(files) | set(reference_files)):
        before = files.get(name, "")
        after = reference_files.get(name, "")
        if before == after:
            continue
        chunks.append(
            "".join(
                difflib.unified_diff(
                    before.splitlines(keepends=True),
                    after.splitlines(keepends=True),
                    fromfile=name,
                    tofile=name,
                )
            )
        )
    return "".join(chunks)


def make_case(
    *,
    subfamily: str,
    seed: int,
    files: dict[str, str],
    reference_files: dict[str, str],
    tests: dict[str, str],
    bug: str,
) -> dict:
    fixed_passed, fixed_output = run_sealed_tests(reference_files, tests)
    if not fixed_passed:
        raise SystemExit(
            f"reference failed its own sealed tests for {subfamily}/{bug}:\n{fixed_output}"
        )
    buggy_passed, buggy_output = run_sealed_tests(files, tests)
    if buggy_passed:
        raise SystemExit(f"bug is not detectable for {subfamily}/{bug}")

    evidence = truncate(buggy_output, 2400)
    case_id = f"{FAMILY}-{subfamily}-{bug}-{seed}"
    user_message = USER_TEMPLATE.format(
        files=render_files(files), evidence=evidence
    )
    digest = hashlib.sha256(
        json.dumps({"files": files, "tests": tests}, sort_keys=True).encode()
    ).hexdigest()
    return {
        "id": case_id,
        "family": FAMILY,
        "subfamily": subfamily,
        "bug": bug,
        "seed": seed,
        "files": files,
        "sealed_tests": tests,
        "reference_files": reference_files,
        "reference_diff": _diff(files, reference_files),
        "evidence": evidence,
        "sha256": digest,
        "prompt": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_message},
        ],
    }
