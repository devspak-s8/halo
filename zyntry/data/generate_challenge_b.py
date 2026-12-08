#!/usr/bin/env python3
"""Generate challenge set B from A with new names, fixtures and values.

Set A is the held-out generalisation check used against the v2 adapter.  Set B
keeps the same security patterns but renames the modules, classes and
functions and changes the fixtures, so it can be used as a held-out set after
v3 is trained on set A.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from zyntry.data.challenge.common import make_case

RENAMES = {
    "class_oauth": (
        ("oauth_service", "token_service"),
        ("OAuthValidator", "TokenValidator"),
        ("InvalidToken", "TokenError"),
    ),
    "rsa_jwt": (
        ("rsa_tokens", "jwt_rsa"),
        ("InvalidToken", "TokenError"),
    ),
    "ecdsa_jwks": (
        ("ecdsa_jwks", "jwks_ec"),
        ("JwksVerifier", "KeySetVerifier"),
        ("InvalidToken", "TokenError"),
    ),
    "multifile_pqc": (
        ("crypto_box", "pqc_box"),
        ("message_service", "envelope_service"),
        ("settings", "config"),
    ),
    "sbom_requirements": (
        ("sbom_audit", "supply_audit"),
        ("audit", "scan"),
    ),
    "edge_semver": (
        ("edge_version", "patch_policy"),
        ("needs_patch", "is_vulnerable"),
    ),
}

FIXTURES = {
    "class_oauth": (
        ("class-oauth-secret", "fresh-oauth-secret"),
        ("https://issuer.example", "https://login.example"),
        ("billing-api", "payments-api"),
        ("user-1", "user-7"),
        ("token-1", "token-7"),
        ("revoked-1", "revoked-7"),
        ("NOW = 1800000000", "NOW = 1800000456"),
    ),
    "rsa_jwt": (
        ("orders-api", "payments-api"),
        ("user-1", "user-7"),
        ("NOW = 1800000000", "NOW = 1800000456"),
    ),
    "ecdsa_jwks": (
        ('"k1"', '"alpha"'),
        ('"k2"', '"beta"'),
        ('"k9"', '"missing"'),
        ("NOW = 1800000000", "NOW = 1800000456"),
    ),
    "multifile_pqc": (
        ("wire-transfer: 42", "invoice: 99"),
    ),
    "sbom_requirements": (
        ("requests", "httpx"),
        ("urllib3", "h11"),
    ),
    "edge_semver": (
        ("1.9.0", "1.8.0"),
        ("2.0.0", "2.1.0"),
        ("10.0.0", "11.0.0"),
        ("9.0.0", "10.0.0"),
        ("0.9.0", "0.8.0"),
        ("1.0.0", "0.9.0"),
        ("1.5.0", "1.4.0"),
    ),
}


def replace_words(text: str, pairs: tuple[tuple[str, str], ...]) -> str:
    for old, new in pairs:
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)
    return text


def rename_file(name: str, pairs: tuple[tuple[str, str], ...]) -> str:
    for old, new in pairs:
        name = re.sub(rf"\b{re.escape(old)}\b", new, name)
    return name


def main() -> None:
    src = Path("zyntry/eval/challenge_cases")
    out = Path("zyntry/eval/challenge_cases_b")
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "families": ["challenge"],
        "subfamilies": [],
        "count": 0,
        "cases": [],
    }
    for path in sorted(src.glob("*.json")):
        original = json.loads(path.read_text(encoding="utf-8"))
        subfamily = original["subfamily"]
        renames = RENAMES[subfamily]
        fixtures = FIXTURES[subfamily]
        files = {
            rename_file(name, renames): replace_words(source, renames)
            for name, source in original["files"].items()
        }
        reference = {
            rename_file(name, renames): replace_words(source, renames)
            for name, source in original["reference_files"].items()
        }
        tests = {
            name: replace_words(replace_words(source, renames), fixtures)
            for name, source in original["sealed_tests"].items()
        }
        case = make_case(
            subfamily=subfamily,
            seed=original["seed"] + 1000,
            files=files,
            reference_files=reference,
            tests=tests,
            bug=original["bug"],
        )
        (out / f"{case['id']}.json").write_text(
            json.dumps(case, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        manifest["cases"].append(
            {
                "id": case["id"],
                "subfamily": case["subfamily"],
                "bug": case["bug"],
                "seed": case["seed"],
                "sha256": case["sha256"],
            }
        )
        if subfamily not in manifest["subfamilies"]:
            manifest["subfamilies"].append(subfamily)
        manifest["count"] += 1
        print(f"generated {case['id']}")
    Path("zyntry/eval/challenge_manifest_b.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {manifest['count']} cases to {out}")


if __name__ == "__main__":
    main()
