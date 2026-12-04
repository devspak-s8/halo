#!/usr/bin/env python3
"""Score a model on sealed fixer cases.

Harness check, no GPU and no downloads:

    python -m zyntry.eval.score --cases zyntry/eval/cases --model mock:reference

A real base model and an optional PEFT adapter:

    python -m zyntry.eval.score --cases zyntry/eval/cases \
        --model hf --model-id Qwen/Qwen3-4B-Instruct-2507 \
        --adapter-id <hf-repo> --seeds 0 1 2

Everything here is stdlib except the optional torch/transformers import in
the HF path and the ``cryptography`` package the PQC sealed tests import; the
public Halo image already ships both. The sealed tests run on stdlib
``unittest``, so the same command runs on the competition image with no
installs and no API tokens.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from zyntry.common import parse_files, run_sealed_tests, wilson


class MockModel:
    """Deterministic harness model: reference fixes every case, broken fixes none."""

    def __init__(self, mode: str) -> None:
        self.mode = mode

    def fix(self, case: dict, seed: int) -> dict[str, str]:
        if self.mode == "reference":
            return dict(case["reference_files"])
        return {}


class HFModel:
    """A Hugging Face causal LM with an optional PEFT adapter."""

    def __init__(
        self,
        model_id: str,
        adapter_id: str | None,
        max_new_tokens: int,
    ) -> None:
        self.model_id = model_id
        self.adapter_id = adapter_id
        self.max_new_tokens = max_new_tokens
        self.tokenizer = None
        self.model = None

    def _load(self) -> None:
        if self.model is not None:
            return
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(self.model_id)
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_id, torch_dtype="auto", device_map="auto"
        )
        if self.adapter_id:
            from peft import PeftModel

            self.model = PeftModel.from_pretrained(self.model, self.adapter_id)
        self.model.eval()

    def fix(self, case: dict, seed: int) -> dict[str, str]:
        import torch

        self._load()
        text = self.tokenizer.apply_chat_template(
            case["prompt"], tokenize=False, add_generation_prompt=True
        )
        inputs = self.tokenizer(text, return_tensors="pt").to(self.model.device)
        # Greedy decoding is deterministic; the seed is recorded for
        # reproducibility. The three repeats are stability checks, not
        # independent samples.
        torch.manual_seed(seed)
        with torch.no_grad():
            output = self.model.generate(
                **inputs, max_new_tokens=self.max_new_tokens, do_sample=False
            )
        new_tokens = output[0][inputs["input_ids"].shape[1] :]
        return parse_files(self.tokenizer.decode(new_tokens, skip_special_tokens=True))


def load_cases(cases_dir: str, limit: int) -> list[dict]:
    paths = sorted(Path(cases_dir).glob("*.json"))
    cases = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    cases.sort(key=lambda case: case["id"])
    return cases[:limit] if limit else cases


def run_model(model, cases: list[dict], seeds: list[int]) -> dict:
    per_seed = []
    for seed in seeds:
        rows = []
        for case in cases:
            generated = model.fix(case, seed)
            files = {
                name: generated.get(name, source)
                for name, source in case["files"].items()
            }
            passed, output = run_sealed_tests(files, case["sealed_tests"])
            rows.append(
                {
                    "id": case["id"],
                    "passed": passed,
                    "detail": None if passed else output[-800:],
                }
            )
        passed = sum(row["passed"] for row in rows)
        total = len(rows)
        low, high = wilson(passed, total)
        per_seed.append(
            {
                "seed": seed,
                "passed": passed,
                "n": total,
                "pass_rate": passed / total if total else 0.0,
                "wilson_low": low,
                "wilson_high": high,
                "cases": rows,
            }
        )
    total_passed = sum(item["passed"] for item in per_seed)
    total_n = sum(item["n"] for item in per_seed)
    # Greedy repeats produce the same cases, so the pooled interval would
    # overstate precision. Report the interval over one run's cases.
    primary = per_seed[0]
    return {
        "per_seed": per_seed,
        "primary": primary,
        "pooled": {
            "passed": total_passed,
            "n": total_n,
            "pass_rate": total_passed / total_n if total_n else 0.0,
            "wilson_low": primary["wilson_low"],
            "wilson_high": primary["wilson_high"],
            "note": "interval is over cases in one greedy run, not over deterministic repeats",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="zyntry/eval/cases")
    parser.add_argument("--model", default="mock:reference")
    parser.add_argument("--model-id", default="Qwen/Qwen3-4B-Instruct-2507")
    parser.add_argument("--adapter-id", default="")
    parser.add_argument("--max-new-tokens", type=int, default=1536)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    cases = load_cases(args.cases, args.limit)
    if not cases:
        raise SystemExit(f"no cases in {args.cases}")

    if args.model.startswith("mock:"):
        mode = args.model.split(":", 1)[1]
        if mode not in {"reference", "broken"}:
            raise SystemExit("mock mode must be reference or broken")
        model = MockModel(mode)
    elif args.model == "hf":
        model = HFModel(args.model_id, args.adapter_id or None, args.max_new_tokens)
    else:
        raise SystemExit("--model must be mock:reference, mock:broken or hf")

    result = {
        "model": args.model,
        "model_id": args.model_id if args.model == "hf" else None,
        "adapter_id": (args.adapter_id or None) if args.model == "hf" else None,
        "cases_dir": args.cases,
        "seeds": args.seeds,
        "n_cases": len(cases),
        **run_model(model, cases, args.seeds),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
