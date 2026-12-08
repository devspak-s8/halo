#!/usr/bin/env python3
"""Generate challenge set C from A with a second rename and fixture pass.

Set A is used to train v3. Set B is the first held-out check. Set C is a
second held-out check with different module, class and function names and
different fixtures. It is useful only if B shows that v3 learned surface
names instead of the repair pattern.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from zyntry.data.challenge.common import make_case

RENAMES = {
    "class_oauth": (
        ("oauth_service", "authn_gateway"),
        ("OAuthValidator", "AccessTokenChecker"),
        ("InvalidToken", "TokenRejected"),
    ),
    "rsa_jwt": (
        ("rsa_tokens", "rs256_guard"),
        ("InvalidToken", "TokenRejected"),
    ),
    "ecdsa_jwks": (
        ("ecdsa_jwks", "es256_registry"),
        ("JwksVerifier", "KeyRegistry"),
        ("InvalidToken", "TokenRejected"),
    ),
    "multifile_pqc": (
        ("crypto_box", "kem_envelope"),
        ("message_service", "relay_service"),
        ("settings", "params"),
    ),
    "sbom_requirements": (
        ("sbom_audit", "dependency_gate"),
        ("audit", "inspect"),
    ),
    "edge_semver": (
        ("edge_version", "version_gate"),
        ("needs_patch", "requires_update"),
    ),
}

FIXTURES = {
    "class_oauth": (
        ("class-oauth-secret", "c-token-secret"),
        ("https://issuer.example", "https://id.example"),
        ("billing-api", "orders-api"),
        ("admin-api", "finance-api"),
        ("https://evil.example", "https://rogue.example"),
        ("user-1", "user-9"),
        ("token-1", "token-9"),
        ("revoked-1", "revoked-9"),
        ("NOW = 1800000000", "NOW = 1800001234"),
    ),
    "rsa_jwt": (
        ("orders-api", "payments-api"),
        ("admin-api", "finance-api"),
        ("user-1", "user-9"),
        ("NOW = 1800000000", "NOW = 1800001234"),
        ("RS512", "RS384"),
        ("rsa-1", "rsa-9"),
    ),
    "ecdsa_jwks": (
        ("k1", "key-a"),
        ("k2", "key-b"),
        ("k9", "key-z"),
        ("u1", "u9"),
        ("NOW = 1800000000", "NOW = 1800001234"),
    ),
    "multifile_pqc": (
        ("wire-transfer: 42", "invoice: 99"),
    ),
    "sbom_requirements": (
        ("requests", "httpx"),
        ("urllib3", "h11"),
        ("event-stream", "ua-parser"),
        ("left-pad", "tinycss"),
    ),
    "edge_semver": (
        ("1.9.0", "1.4.0"),
        ("2.0.0", "2.2.0"),
        ("10.0.0", "12.0.0"),
        ("9.0.0", "11.0.0"),
        ("0.9.0", "0.7.0"),
        ("1.5.0", "1.6.0"),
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
    out = Path("zyntry/eval/challenge_cases_c")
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
            seed=original["seed"] + 2000,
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
                "subfamily": subfamily,
                "bug": original["bug"],
                "seed": case["seed"],
                "sha256": case["sha256"],
            }
        )
        if subfamily not in manifest["subfamilies"]:
            manifest["subfamilies"].append(subfamily)
        manifest["count"] += 1
        print(f"generated {case['id']}")
    Path("zyntry/eval/challenge_manifest_c.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {manifest['count']} cases to {out}")


if __name__ == "__main__":
    main()
