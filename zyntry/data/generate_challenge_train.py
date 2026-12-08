#!/usr/bin/env python3
"""Build the v3 training file: v2 rows plus the challenge-A examples.

Challenge set A is used for training v3.  Set B (renamed modules and fresh
fixtures) stays held out.  The challenge rows are repeated a small number of
times so a 20-row family is not drowned by the 2,440-row v2 corpus.
"""

from __future__ import annotations

import json
from pathlib import Path

from zyntry.common import render_files

REPEATS = 6
V2 = Path("zyntry/data/generated/train_hardened_v2.jsonl")
CASES = Path("zyntry/eval/challenge_cases")
OUT = Path("zyntry/data/generated/train_hardened_v3.jsonl")


def main() -> None:
    v2_rows = [json.loads(line) for line in V2.read_text(encoding="utf-8").splitlines()]
    challenge_rows = []
    for path in sorted(CASES.glob("*.json")):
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
    print(f"  challenge: {len(challenge_rows)} ({len(challenge_rows) // REPEATS} cases x {REPEATS})")


if __name__ == "__main__":
    main()
