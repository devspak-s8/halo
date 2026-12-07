#!/usr/bin/env python3
"""Generate extra hardening rows for variants missed by the 40000-41199 sweep.

The 1,200-row sweep selects a subfamily by seed modulo 6 and a bug by seed
modulo the bug count. With 8 device-code bugs and 8 DPoP bugs, that interaction
missed four variants in each family. This supplement fills exactly those gaps
with disjoint seeds starting at 80000.
"""

from __future__ import annotations

import json
from pathlib import Path

from zyntry.common import render_files
from zyntry.data.hardening import device_code, dpop

MISSING = {
    device_code: ("skip_client", "skip_ip", "skip_mfa", "skip_compliant"),
    dpop: ("no_typ_check", "no_htm", "no_iat", "no_ath"),
}
PER_VARIANT = 30
BASE_SEED = 80000


def first_seed(base: int, index: int, modulus: int) -> int:
    return base + ((index - base) % modulus)


def main() -> None:
    out = Path("zyntry/data/generated/hardening_supplement")
    cases_dir = out / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for module, bugs in MISSING.items():
        for bug in bugs:
            index = module.BUGS.index(bug)
            start = first_seed(BASE_SEED, index, len(module.BUGS))
            for step in range(PER_VARIANT):
                seed = start + step * len(module.BUGS)
                case = module.build(seed)
                if case["bug"] != bug:
                    raise SystemExit(f"seed {seed} selected {case['bug']}, wanted {bug}")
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
                    json.dumps(case, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                print(f"generated {case['id']}")
    with (out / "train.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows to {out / 'train.jsonl'}")


if __name__ == "__main__":
    main()
