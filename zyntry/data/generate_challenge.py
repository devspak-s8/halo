#!/usr/bin/env python3
"""Generate the independent challenge cases.

Run from the repo root:

    python -m zyntry.data.generate_challenge

The cases go to ``zyntry/eval/challenge_cases`` and the manifest to
``zyntry/eval/challenge_manifest.json``.  They are not used for training.
"""

from __future__ import annotations

import json
from pathlib import Path

from zyntry.data import challenge


def main() -> None:
    cases_dir = Path("zyntry/eval/challenge_cases")
    cases_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "families": ["challenge"],
        "subfamilies": list(challenge.SUBFAMILIES),
        "count": 0,
        "cases": [],
    }
    for case in challenge.build_all():
        (cases_dir / f"{case['id']}.json").write_text(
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
        manifest["count"] += 1
        print(f"generated {case['id']}")
    Path("zyntry/eval/challenge_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {manifest['count']} cases to {cases_dir}")


if __name__ == "__main__":
    main()
