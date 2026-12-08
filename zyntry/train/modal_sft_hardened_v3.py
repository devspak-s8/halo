"""Run the combined core + security hardening v2 SFT on Modal.

Usage, from the repo root:

    modal run zyntry/train/modal_sft_hardened_v3.py --max-steps 1 --wait
    modal run zyntry/train/modal_sft_hardened_v3.py

The second form spawns the function and returns immediately, so a local
connection drop cannot cancel the training. Checkpoints land on the
`halo-runs` volume under `/checkpoints/qwen3-4b-fixer-hardened-v3`.
"""

from pathlib import Path

import modal

APP_NAME = "zyntry-fixer-sft-hardened-v3"
IMAGE = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
VOLUME_NAME = "halo-runs"
RUN_DIR = "/mnt/halo/checkpoints/qwen3-4b-fixer-hardened-v3"
_here = Path(__file__).resolve()
REPO_ROOT = _here.parents[2] if len(_here.parents) > 2 else Path("/workspace")

image = (
    modal.Image.from_registry(IMAGE)
    .entrypoint([])
    .run_commands("mkdir -p /workspace/zyntry/train /workspace/zyntry/data/generated")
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
        str(REPO_ROOT / "zyntry/train/qwen3-4b-fixer-hardened-v3.yaml"),
        "/workspace/zyntry/train/qwen3-4b-fixer-hardened-v3.yaml",
    )
    .add_local_file(
        str(REPO_ROOT / "zyntry/data/generated/train_hardened_v3.jsonl"),
        "/workspace/zyntry/data/generated/train_hardened_v3.jsonl",
    )
)

app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True, version=2)


@app.function(
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[modal.Secret.from_name("huggingface-secret")],
    timeout=4 * 3600,
)
def train(max_steps: int = 0) -> int:
    import os
    import subprocess

    for subdir in ("hf", "hf/datasets", "tmp", "checkpoints"):
        Path("/mnt/halo", subdir).mkdir(parents=True, exist_ok=True)

    os.chdir("/workspace")
    cmd = [
        "halo",
        "launch",
        "sft",
        "zyntry/train/qwen3-4b-fixer-hardened-v3.yaml",
        f"--output_dir={RUN_DIR}",
        "--report_to=none",
    ]
    if max_steps:
        cmd.append(f"--max_steps={max_steps}")
    print("RUN " + " ".join(cmd), flush=True)
    result = subprocess.run(cmd, check=False)
    import time
    for attempt in range(5):
        try:
            volume.commit()
            break
        except Exception as exc:
            print(f"volume commit failed ({attempt + 1}/5): {exc}", flush=True)
            time.sleep(5)
    return result.returncode


@app.local_entrypoint()
def main(max_steps: int = 0, wait: bool = False) -> None:
    if wait:
        rc = train.remote(max_steps=max_steps)
        if rc != 0:
            raise SystemExit(rc)
    else:
        call = train.spawn(max_steps=max_steps)
        print(f"spawned {call}")
