#!/usr/bin/env python3
"""Check near-duplicate overlap between training rows and eval cases.

    python -m zyntry.eval.contamination \
        --train zyntry/data/generated/train.jsonl \
        --cases zyntry/eval/cases --threshold 0.6

Reports the highest Jaccard similarity per training row against any eval
case, and every pair over the threshold. Exact source hashes are reported
separately.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SHINGLE = 8


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def shingles(text: str, size: int = SHINGLE) -> set[tuple[str, ...]]:
    tokens = words(text)
    if len(tokens) < size:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[index : index + size]) for index in range(len(tokens) - size + 1)}


def jaccard(left: set, right: set) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def row_text(row: dict) -> str:
    return "\n".join(message.get("content", "") for message in row.get("prompt", []))


def case_text(case: dict) -> str:
    parts = list(case.get("files", {}).values()) + list(case.get("sealed_tests", {}).values())
    return "\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", default="zyntry/data/generated/train.jsonl")
    parser.add_argument("--cases", default="zyntry/eval/cases")
    parser.add_argument("--threshold", type=float, default=0.6)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in Path(args.train).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    case_paths = sorted(Path(args.cases).glob("*.json"))
    cases = [json.loads(path.read_text(encoding="utf-8")) for path in case_paths]

    train_shingles = [(row["id"], shingles(row_text(row))) for row in rows]
    report = {"threshold": args.threshold, "train_rows": len(rows), "cases": len(cases), "pairs": [], "closest": []}
    maximum = 0.0
    for case in cases:
        case_shingles = shingles(case_text(case))
        best = (None, 0.0)
        for row_id, row_shingles in train_shingles:
            score = jaccard(row_shingles, case_shingles)
            if score > best[1]:
                best = (row_id, score)
            if score > maximum:
                maximum = score
            if score > args.threshold:
                report["pairs"].append(
                    {"case": case["id"], "train_row": row_id, "jaccard": round(score, 4)}
                )
        report["closest"].append({"case": case["id"], "closest_train_row": best[0], "jaccard": round(best[1], 4)})
    report["max_jaccard"] = round(maximum, 4)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
