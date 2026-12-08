"""Score a trained Fixer adapter on the sealed cases with the Halo image.

Usage, from the repo root:

    modal run zyntry/train/modal_eval.py --adapter /mnt/halo/checkpoints/qwen3-4b-fixer/checkpoint-XXX
    modal run zyntry/train/modal_eval.py                 # base model, no adapter

The function runs the same `python -m zyntry.eval.score` command used locally,
on the public Halo image, with the 20 held-out cases and three repeats. The
JSON report is written to `/mnt/halo/results/{base,adapter}.json` and printed.
"""

from pathlib import Path

import modal

APP_NAME = "zyntry-fixer-eval"
IMAGE = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
VOLUME_NAME = "halo-runs"
_here = Path(__file__).resolve()
REPO_ROOT = _here.parents[2] if len(_here.parents) > 2 else Path("/workspace")

image = (
    modal.Image.from_registry(IMAGE)
    .entrypoint([])
    .run_commands("mkdir -p /workspace/zyntry/eval/cases")
    .env(
        {
            "PYTHONPATH": "/workspace",
            "CUDA_DEVICE_MAX_CONNECTIONS": "1",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": "/mnt/halo/hf",
            "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets",
            "TMPDIR": "/mnt/halo/tmp",
            "HALO_DATA_ROOT": "/mnt/halo",
        }
    )
    .add_local_file(
        str(REPO_ROOT / "zyntry/__init__.py"),
        "/workspace/zyntry/__init__.py",
    )
    .add_local_file(
        str(REPO_ROOT / "zyntry/common.py"),
        "/workspace/zyntry/common.py",
    )
    .add_local_file(
        str(REPO_ROOT / "zyntry/eval/__init__.py"),
        "/workspace/zyntry/eval/__init__.py",
    )
    .add_local_file(
        str(REPO_ROOT / "zyntry/eval/score.py"),
        "/workspace/zyntry/eval/score.py",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/cases"),
        "/workspace/zyntry/eval/cases",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/fresh_cases"),
        "/workspace/zyntry/eval/fresh_cases",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/fresh_cases_b"),
        "/workspace/zyntry/eval/fresh_cases_b",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/hardening_cases"),
        "/workspace/zyntry/eval/hardening_cases",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/challenge_cases"),
        "/workspace/zyntry/eval/challenge_cases",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/challenge_cases_b"),
        "/workspace/zyntry/eval/challenge_cases_b",
    )
    .add_local_dir(
        str(REPO_ROOT / "zyntry/eval/challenge_cases_c"),
        "/workspace/zyntry/eval/challenge_cases_c",
    )
)

app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True, version=2)

SUITES = {
    "official": "zyntry/eval/cases",
    "fresh-a": "zyntry/eval/fresh_cases",
    "fresh-b": "zyntry/eval/fresh_cases_b",
    "hardening": "zyntry/eval/hardening_cases",
    "challenge": "zyntry/eval/challenge_cases",
    "challenge-b": "zyntry/eval/challenge_cases_b",
    "challenge-c": "zyntry/eval/challenge_cases_c",
}


def _commit_volume() -> None:
    """Commit with retries so a transient conflict does not lose a result."""
    import time

    for attempt in range(5):
        try:
            volume.commit()
            return
        except Exception as exc:
            print(f"volume commit failed ({attempt + 1}/5): {exc}", flush=True)
            time.sleep(5)
    raise RuntimeError("volume commit failed after 5 attempts")


@app.function(
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[modal.Secret.from_name("huggingface-secret")],
    timeout=3600,
)
def evaluate(
    adapter: str = "",
    seeds: str = "0 1 2",
    max_new_tokens: int = 1536,
    cases: str = "zyntry/eval/cases",
    tag: str = "",
) -> str:
    import os
    import subprocess

    os.makedirs("/mnt/halo/results", exist_ok=True)
    os.chdir("/workspace")
    cmd = [
        "python",
        "-m",
        "zyntry.eval.score",
        "--cases",
        cases,
        "--model",
        "hf",
        "--model-id",
        "Qwen/Qwen3-4B-Instruct-2507",
        "--seeds",
        *seeds.split(),
        "--max-new-tokens",
        str(max_new_tokens),
    ]
    if adapter:
        cmd.extend(["--adapter-id", adapter])
    print("RUN " + " ".join(cmd), flush=True)
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout, flush=True)
    if result.stderr:
        print(result.stderr, flush=True)
    if result.returncode != 0:
        raise RuntimeError(f"score failed with exit code {result.returncode}")

    name = tag or ("adapter" if adapter else "base")
    out_path = f"/mnt/halo/results/{name}.json"
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(result.stdout)
    _commit_volume()
    return out_path


@app.function(
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[modal.Secret.from_name("huggingface-secret")],
    timeout=7200,
)
def evaluate_suite(
    adapter: str = "",
    seeds: str = "0 1 2",
    max_new_tokens: int = 1536,
    suites: str = "official,fresh-a,fresh-b,hardening",
    tag_prefix: str = "",
) -> str:
    """Score one adapter on several suites in one container, then commit once.

    The hardening suite uses one seed by default because it already has one
    case per bug variant. The core suites use the requested seeds.
    """
    import json
    import os
    import subprocess

    os.makedirs("/mnt/halo/results", exist_ok=True)
    os.chdir("/workspace")
    summary = {}
    for name in [item.strip() for item in suites.split(",") if item.strip()]:
        if name not in SUITES:
            raise ValueError(f"unknown suite: {name}")
        cases = SUITES[name]
        suite_seeds = "0" if name == "hardening" else seeds
        cmd = [
            "python",
            "-m",
            "zyntry.eval.score",
            "--cases",
            cases,
            "--model",
            "hf",
            "--model-id",
            "Qwen/Qwen3-4B-Instruct-2507",
            "--seeds",
            *suite_seeds.split(),
            "--max-new-tokens",
            str(max_new_tokens),
        ]
        if adapter:
            cmd.extend(["--adapter-id", adapter])
        print("RUN " + " ".join(cmd), flush=True)
        result = subprocess.run(cmd, capture_output=True, text=True)
        print(result.stdout, flush=True)
        if result.stderr:
            print(result.stderr, flush=True)
        if result.returncode != 0:
            raise RuntimeError(f"score failed for {name} with exit code {result.returncode}")
        data = json.loads(result.stdout)
        out_path = f"/mnt/halo/results/{tag_prefix}{name}.json"
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write(result.stdout)
        primary = data["primary"]
        summary[name] = {
            "passed": primary["passed"],
            "n": primary["n"],
            "wilson_low": primary["wilson_low"],
            "wilson_high": primary["wilson_high"],
            "failures": [
                row["id"] for row in primary["cases"] if not row["passed"]
            ],
        }
    _commit_volume()
    return json.dumps(summary, indent=2, sort_keys=True)


@app.local_entrypoint()
def spawn_suite(
    adapter: str = "",
    seeds: str = "0",
    max_new_tokens: int = 1536,
    suites: str = "official",
    tag_prefix: str = "",
) -> None:
    """Spawn a suite evaluation and return without waiting for it."""
    call = evaluate_suite.spawn(
        adapter=adapter,
        seeds=seeds,
        max_new_tokens=max_new_tokens,
        suites=suites,
        tag_prefix=tag_prefix,
    )
    print(f"spawned {call}")


@app.local_entrypoint()
def main(
    adapter: str = "",
    seeds: str = "0 1 2",
    cases: str = "zyntry/eval/cases",
    tag: str = "",
    max_new_tokens: int = 1536,
    suite: str = "",
    tag_prefix: str = "",
) -> None:
    if suite:
        print(
            "REPORT",
            evaluate_suite.remote(
                adapter=adapter,
                seeds=seeds,
                suites=suite,
                tag_prefix=tag_prefix,
                max_new_tokens=max_new_tokens,
            ),
        )
        return
    print(
        "REPORT",
        evaluate.remote(
            adapter=adapter,
            seeds=seeds,
            cases=cases,
            tag=tag,
            max_new_tokens=max_new_tokens,
        ),
    )
