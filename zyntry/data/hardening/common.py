"""Shared case builder for the security hardening families."""

from __future__ import annotations

import difflib
import hashlib

from zyntry.common import SYSTEM, USER_TEMPLATE, render_files, run_sealed_tests, truncate

FAMILY = "security_hardening"


def make_case(
    *,
    subfamily: str,
    seed: int,
    module: str,
    buggy: str,
    fixed: str,
    tests: dict[str, str],
    bug: str,
) -> dict:
    fixed_passed, fixed_output = run_sealed_tests({module: fixed}, tests)
    if not fixed_passed:
        raise SystemExit(
            f"fixed version failed its own sealed tests for {subfamily}/{bug}:\n{fixed_output}"
        )
    buggy_passed, buggy_output = run_sealed_tests({module: buggy}, tests)
    if buggy_passed:
        raise SystemExit(f"bug is not detectable for {subfamily}/{bug}")

    evidence = truncate(buggy_output, 2400)
    case_id = f"{FAMILY}-{subfamily}-{bug}-{seed}"
    user_message = USER_TEMPLATE.format(
        files=render_files({module: buggy}), evidence=evidence
    )
    diff = "".join(
        difflib.unified_diff(
            buggy.splitlines(keepends=True),
            fixed.splitlines(keepends=True),
            fromfile=module,
            tofile=module,
        )
    )
    digest = hashlib.sha256((buggy + "\n" + tests["test_sealed.py"]).encode()).hexdigest()
    return {
        "id": case_id,
        "family": FAMILY,
        "subfamily": subfamily,
        "bug": bug,
        "seed": seed,
        "files": {module: buggy},
        "sealed_tests": tests,
        "reference_files": {module: fixed},
        "reference_diff": diff,
        "evidence": evidence,
        "sha256": digest,
        "prompt": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_message},
        ],
    }
