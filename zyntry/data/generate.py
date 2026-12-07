#!/usr/bin/env python3
"""Generate fixer SFT rows and sealed eval cases.

A case is a small Python module with one planted, test-detectable bug. The
sealed tests are generated with the case and never included in the model
prompt: the model sees the artifact and the failing test output, and must
return the corrected file.

Run from the repo root:

    python -m zyntry.data.generate --count 3 --seed 1000 \
        --out zyntry/data/samples --cases zyntry/data/samples/cases

    python -m zyntry.data.generate --count 5 --seed 9000 \
        --out zyntry/data/generated --cases zyntry/eval/cases

The second command creates held-out eval cases. Keep the seed ranges apart:
training and eval must not share cases.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import random
from pathlib import Path

from zyntry.common import SYSTEM, USER_TEMPLATE, render_files, run_sealed_tests, truncate
from zyntry.data import hardening, pqc

FAMILY = "token_auth"
CORE_FAMILIES = ("token_auth", pqc.FAMILY)
FAMILIES = (*CORE_FAMILIES, hardening.FAMILY)
MODULES = ("auth.py", "tokens.py", "session_auth.py", "token_auth.py")

BUGS = {
    "accept_none_alg": "accepts a token whose header algorithm is not HS256",
    "skip_signature": "never verifies the HMAC signature",
    "skip_expiry": "never checks the exp claim",
    "skip_future_iat": "never rejects a token issued in the future",
}

BASE_HEAD = '''\
import base64
import hashlib
import hmac
import json
import time


def _b64d(part):
    pad = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + pad)


def _b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _sign(header_b64, payload_b64, secret):
    message = f"{header_b64}.{payload_b64}".encode()
    digest = hmac.new(secret.encode(), message, hashlib.sha256).digest()
    return _b64e(digest)


def verify_token(token, secret, now=None):
    if now is None:
        now = int(time.time())
    try:
        header_b64, payload_b64, signature = token.split(".")
        header = json.loads(_b64d(header_b64))
        payload = json.loads(_b64d(payload_b64))
    except Exception:
        return False
'''

BLOCKS = {
    "accept_none_alg": '\n    if header.get("alg") != "HS256":\n        return False\n',
    "skip_signature": (
        "\n    expected = _sign(header_b64, payload_b64, secret)\n"
        "    if not hmac.compare_digest(expected, signature):\n"
        "        return False\n"
    ),
    "skip_expiry": (
        '\n    exp = payload.get("exp")\n'
        "    if exp is not None and now >= int(exp):\n"
        "        return False\n"
    ),
    "skip_future_iat": (
        '\n    iat = payload.get("iat")\n'
        "    if iat is not None and int(iat) > now:\n"
        "        return False\n"
    ),
}

TAIL = "\n    return True\n"

TEST_TEMPLATE = '''\
import json
import unittest

from {module_stem} import verify_token

SECRET = "{secret}"
NOW = {now}


def _b64e(data):
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(header, payload, secret=SECRET):
    import hashlib
    import hmac
    import json
    h = _b64e(json.dumps(header, separators=(",", ":")).encode())
    p = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64e(hmac.new(secret.encode(), f"{{h}}.{{p}}".encode(), hashlib.sha256).digest())
    return f"{{h}}.{{p}}.{{sig}}"


VALID = make_token({{"alg": "HS256", "typ": "JWT"}}, {{"sub": "{user}", "iat": NOW - 10, "exp": NOW + 3600}})


class SealedTests(unittest.TestCase):
    def test_valid_token(self):
        self.assertTrue(verify_token(VALID, SECRET, NOW))

    def test_tampered_signature(self):
        token = make_token({{"alg": "HS256", "typ": "JWT"}}, {{"sub": "{user}", "iat": NOW - 10, "exp": NOW + 3600}}, secret="wrong-secret")
        self.assertFalse(verify_token(token, SECRET, NOW))

    def test_expired_token(self):
        token = make_token({{"alg": "HS256", "typ": "JWT"}}, {{"sub": "{user}", "iat": NOW - 7200, "exp": NOW - 1}})
        self.assertFalse(verify_token(token, SECRET, NOW))

    def test_rejects_non_hs256_algorithm(self):
        token = make_token({{"alg": "none", "typ": "JWT"}}, {{"sub": "{user}", "iat": NOW - 10, "exp": NOW + 3600}})
        self.assertFalse(verify_token(token, SECRET, NOW))

    def test_rejects_future_issued_at(self):
        token = make_token({{"alg": "HS256", "typ": "JWT"}}, {{"sub": "{user}", "iat": NOW + 3600, "exp": NOW + 7200}})
        self.assertFalse(verify_token(token, SECRET, NOW))

    def test_rejects_malformed_token(self):
        self.assertFalse(verify_token("not-a-token", SECRET, NOW))
'''


def source_for(bug: str | None) -> str:
    parts = [BASE_HEAD]
    for name, block in BLOCKS.items():
        if name != bug:
            parts.append(block)
    parts.append(TAIL)
    return "".join(parts)


def build_token_auth_case(seed: int) -> dict:
    rng = random.Random(seed)
    bug = sorted(BUGS)[(seed // 2) % len(BUGS)]
    module = rng.choice(MODULES)
    stem = module[:-3]
    secret = "s_" + rng.getrandbits(64).to_bytes(8, "big").hex()
    user = "u_" + rng.getrandbits(32).to_bytes(4, "big").hex()
    now = rng.randint(1_700_000_000, 1_800_000_000)

    fixed = source_for(None)
    buggy = source_for(bug)
    tests = {
        "test_sealed.py": TEST_TEMPLATE.format(
            module_stem=stem, secret=secret, user=user, now=now
        )
    }

    fixed_passed, fixed_output = run_sealed_tests({module: fixed}, tests)
    buggy_passed, buggy_output = run_sealed_tests({module: buggy}, tests)
    if not fixed_passed:
        raise SystemExit(f"fixed version failed its own sealed tests:\n{fixed_output}")
    if buggy_passed:
        raise SystemExit(f"bug is not detectable by the sealed tests: {bug}")

    evidence = truncate(buggy_output, 2400)
    case_id = f"{FAMILY}-{bug}-{seed}"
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


def build_case(seed: int, family: str) -> dict:
    if family == pqc.FAMILY:
        return pqc.build_case(seed)
    if family == hardening.FAMILY:
        return hardening.build_case(seed)
    if family == FAMILY:
        return build_token_auth_case(seed)
    raise SystemExit(f"unknown family: {family}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--seed", type=int, default=1000)
    parser.add_argument(
        "--family",
        choices=(*FAMILIES, "both"),
        default="both",
        help=(
            "case family to generate; 'both' alternates token_auth and "
            "pqc_migration; security_hardening rotates its six subfamilies"
        ),
    )
    parser.add_argument("--out", default="zyntry/data/generated")
    parser.add_argument("--cases", default="zyntry/data/generated/cases")
    args = parser.parse_args()

    out = Path(args.out)
    cases_dir = Path(args.cases)
    out.mkdir(parents=True, exist_ok=True)
    cases_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    manifest = {
        "families": [],
        "count": args.count,
        "seed": args.seed,
        "bugs": BUGS,
        "pqc_subfamilies": list(pqc.SUBFAMILIES),
        "hardening_subfamilies": list(hardening.SUBFAMILIES),
        "hardening_bugs": hardening.bug_names(),
        "cases": [],
    }
    seen_families: set[str] = set()
    for index in range(args.count):
        seed = args.seed + index
        if args.family == "both":
            family = CORE_FAMILIES[index % len(CORE_FAMILIES)]
        else:
            family = args.family
        case = build_case(seed, family)
        seen_families.add(case["family"])
        rows.append(
            {
                "id": case["id"],
                "family": case["family"],
                "bug": case["bug"],
                "prompt": case["prompt"]
                + [
                    {
                        "role": "assistant",
                        "content": render_files(case["reference_files"]),
                    }
                ],
            }
        )
        (cases_dir / f"{case['id']}.json").write_text(
            json.dumps(case, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        manifest["cases"].append(
            {
                "id": case["id"],
                "family": case["family"],
                "bug": case["bug"],
                "seed": seed,
                "sha256": case["sha256"],
            }
        )
        print(f"generated {case['id']}")

    manifest["families"] = sorted(seen_families)

    with (out / "train.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {len(rows)} rows to {out / 'train.jsonl'}")
    print(f"wrote {len(rows)} cases to {cases_dir}")


if __name__ == "__main__":
    main()
