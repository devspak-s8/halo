"""Shared prompt format, file parsing and statistics for the Zyntry fixer."""

from __future__ import annotations

import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SYSTEM = (
    "You are the Proponent in an AI courtroom. An artifact has failed a sealed "
    "test. Repair or migrate the artifact so the sealed test passes without "
    "weakening it.\n\n"
    "Rules:\n"
    "- Return the corrected file(s) only, each as: ### FILE: <path> followed by one fenced code block.\n"
    "- Do not edit tests. Do not add prose, explanations, or commentary.\n"
    "- Keep the public interface unchanged."
)

USER_TEMPLATE = (
    "ARTIFACT\n{files}\n\n"
    "SEALED TEST OUTPUT\n{evidence}\n\n"
    "Return the corrected file(s) only."
)

FILE_RE = re.compile(r"### FILE:\s*(\S+)\s*\n```(?:python)?\s*\n(.*?)\n```", re.DOTALL)


def render_files(files: dict[str, str]) -> str:
    blocks = []
    for name, src in files.items():
        blocks.append(f"### FILE: {name}\n```python\n{src.rstrip()}\n```")
    return "\n\n".join(blocks)


def parse_files(text: str) -> dict[str, str]:
    return {match.group(1): match.group(2) + "\n" for match in FILE_RE.finditer(text)}


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n...[truncated]"


def run_sealed_tests(
    files: dict[str, str], tests: dict[str, str], timeout: int = 60
) -> tuple[bool, str]:
    """Write the artifact and the sealed tests to a temp dir and run unittest."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, src in {**files, **tests}.items():
            (root / name).write_text(src, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "-v"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", "replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", "replace")
            detail = (stdout + stderr).strip()
            note = f"sealed tests timed out after {timeout}s"
            return False, f"{note}\n{detail}".strip()
        return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial pass rate."""
    if total <= 0:
        return 0.0, 0.0
    p = passed / total
    denom = 1.0 + z * z / total
    centre = p + z * z / (2.0 * total)
    margin = z * math.sqrt(p * (1.0 - p) / total + z * z / (4.0 * total * total))
    return max(0.0, (centre - margin) / denom), min(1.0, (centre + margin) / denom)
