#!/usr/bin/env python3
"""Generate the held-out security hardening eval, one case per bug variant.

Seeds are disjoint from training (40000-41199) and from the core eval sets
(9000-9019, 10000-10019, 11000-11019). The cases directory contains only case
JSON files so ``zyntry.eval.score`` can load it directly. The manifest is kept
one level up.
"""

from __future__ import annotations

import json
from pathlib import Path

from zyntry.data.hardening import device_code, dpop, edge_patch, jwks, oauth, sbom

MODULES = (oauth, device_code, jwks, dpop, sbom, edge_patch)
BASE_SEEDS = {
    oauth.SUBFAMILY: 60000,
    device_code.SUBFAMILY: 60100,
    jwks.SUBFAMILY: 60200,
    dpop.SUBFAMILY: 60300,
    sbom.SUBFAMILY: 60400,
    edge_patch.SUBFAMILY: 60500,
}


def seed_for(base: int, index: int, modulus: int) -> int:
    return base + ((index - base) % modulus)


def main() -> None:
    cases_dir = Path("zyntry/eval/hardening_cases")
    cases_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"families": ["security_hardening"], "count": 0, "cases": []}
    for module in MODULES:
        base = BASE_SEEDS[module.SUBFAMILY]
        for index, bug in enumerate(module.BUGS):
            seed = seed_for(base, index, len(module.BUGS))
            case = module.build(seed)
            if case["bug"] != bug:
                raise SystemExit(f"seed {seed} selected {case['bug']}, wanted {bug}")
            (cases_dir / f"{case['id']}.json").write_text(
                json.dumps(case, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            manifest["cases"].append(
                {
                    "id": case["id"],
                    "subfamily": case["subfamily"],
                    "bug": case["bug"],
                    "seed": seed,
                    "sha256": case["sha256"],
                }
            )
            manifest["count"] += 1
            print(f"generated {case['id']}")
    Path("zyntry/eval/hardening_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {manifest['count']} cases to {cases_dir}")


if __name__ == "__main__":
    main()
