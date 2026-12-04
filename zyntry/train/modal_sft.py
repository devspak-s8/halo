"""Run the Zyntry Fixer SFT on Modal with the public Halo image.

Usage, from the repo root:

    modal run zyntry/train/modal_sft.py --max-steps 1   # smoke test
    modal run zyntry/train/modal_sft.py                 # full 3-epoch run

The image is pinned to Halo 1.3.0. The config and the 1,000-row training set
are copied into /workspace so `halo launch sft` sees the same paths as a local
run. Checkpoints land on the `halo-runs` Modal volume under
`/checkpoints/qwen3-4b-fixer`.
"""

from pathlib import Path

import modal

APP_NAME = "zyntry-fixer-sft"
IMAGE = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
VOLUME_NAME = "halo-runs"
RUN_DIR = "/mnt/halo/checkpoints/qwen3-4b-fixer"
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
        str(REPO_ROOT / "zyntry/train/qwen3-4b-fixer-lora.yaml"),
        "/workspace/zyntry/train/qwen3-4b-fixer-lora.yaml",
    )
    .add_local_file(
        str(REPO_ROOT / "zyntry/data/generated/train.jsonl"),
        "/workspace/zyntry/data/generated/train.jsonl",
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
        "zyntry/train/qwen3-4b-fixer-lora.yaml",
        f"--output_dir={RUN_DIR}",
        "--report_to=none",
    ]
    if max_steps:
        cmd.append(f"--max_steps={max_steps}")
    print("RUN " + " ".join(cmd), flush=True)
    result = subprocess.run(cmd, check=False)
    volume.commit()
    return result.returncode


@app.local_entrypoint()
def main(max_steps: int = 0) -> None:
    rc = train.remote(max_steps=max_steps)
    if rc != 0:
        raise SystemExit(rc)
