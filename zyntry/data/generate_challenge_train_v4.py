#!/usr/bin/env python3
"""Build the v4 training file: v2 rows plus challenge A and B.

Challenge A was used for v3. If v3 fails the renamed challenge B, v4 trains on
both A and B and keeps challenge C as the held-out check. Each challenge case
is repeated six times so it is not drowned by the 2,440-row v2 corpus.
"""

from __future__ import annotations

import json
from pathlib import Path

from zyntry.common import render_files

REPEATS = 6
V2 = Path("zyntry/data/generated/train_hardened_v2.jsonl")
CASE_DIRS = (
    Path("zyntry/eval/challenge_cases"),
    Path("zyntry/eval/challenge_cases_b"),
)
OUT = Path("zyntry/data/generated/train_hardened_v4.jsonl")


def main() -> None:
    v2_rows = [json.loads(line) for line in V2.read_text(encoding="utf-8").splitlines()]
    challenge_rows = []
    for cases_dir in CASE_DIRS:
        for path in sorted(cases_dir.glob("*.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            base = {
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
            for repeat in range(REPEATS):
                row = dict(base)
                row["id"] = f"{case['id']}-r{repeat}"
                challenge_rows.append(row)
    rows = v2_rows + challenge_rows
    with OUT.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows to {OUT}")
    print(f"  v2: {len(v2_rows)}")
    print(
        f"  challenge: {len(challenge_rows)} "
        f"({len(challenge_rows) // REPEATS} cases x {REPEATS})"
    )


if __name__ == "__main__":
    main()
