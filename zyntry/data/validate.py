#!/usr/bin/env python3
"""Validate fixer SFT rows before training or upload.

    python -m zyntry.data.validate zyntry/data/generated/train.jsonl

Checks the shape Halo's SFT loader needs: one `prompt` column, a list of
role/content messages, roles from the allowed set, the last turn an
assistant turn, and unique ids.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROLES = {"system", "user", "assistant"}


def check_row(row: dict, line: int) -> list[str]:
    errors = []
    prompt = row.get("prompt")
    if not isinstance(prompt, list) or not prompt:
        return [f"line {line}: prompt must be a non-empty list"]
    for index, message in enumerate(prompt):
        if not isinstance(message, dict):
            errors.append(f"line {line}: message {index} is not an object")
            continue
        role = message.get("role")
        content = message.get("content")
        if role not in ROLES:
            errors.append(f"line {line}: message {index} has role {role!r}")
        if not isinstance(content, str) or not content.strip():
            errors.append(f"line {line}: message {index} has empty content")
    if prompt and prompt[-1].get("role") != "assistant":
        errors.append(f"line {line}: last message is not an assistant turn")
    if not row.get("id"):
        errors.append(f"line {line}: missing id")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in Path(args.path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    errors = []
    seen = set()
    for line, row in enumerate(rows, start=1):
        errors.extend(check_row(row, line))
        row_id = row.get("id")
        if row_id in seen:
            errors.append(f"line {line}: duplicate id {row_id}")
        seen.add(row_id)
    print(json.dumps({"rows": len(rows), "unique_ids": len(seen), "errors": errors}, indent=2))
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
