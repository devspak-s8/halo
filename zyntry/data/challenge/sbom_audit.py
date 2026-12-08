"""Requirements-file supply-chain audit.

The training SBOM family works on structured dictionaries.  This family
parses a realistic requirements.txt with hashes and emits findings for
unpinned, missing-hash, denied and non-allowlisted packages.
"""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "sbom_requirements"
MODULE = "sbom_audit.py"
BUGS = ("skip_unpinned", "skip_hash")

BASE = '''\
import re


def audit(requirements: str, policy: dict) -> list[str]:
    findings = []
    for raw in requirements.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name_part, _, hash_part = line.partition(" --hash=")
        name = re.split(r"[<>=!~]", name_part, 1)[0].strip()
        pinned = "==" in name_part and name_part.split("==", 1)[1].strip() != ""
'''

CHECKS = {
    "skip_unpinned": '''\
        if not pinned:
            findings.append(f"{name}: unpinned")
''',
    "skip_hash": '''\
        if not hash_part.startswith("sha256:"):
            findings.append(f"{name}: missing hash")
''',
    "skip_deny": '''\
        if name in policy.get("deny", []):
            findings.append(f"{name}: denied")
''',
    "skip_allow": '''\
        allowed = policy.get("allow")
        if allowed is not None and name not in allowed:
            findings.append(f"{name}: not allowed")
''',
}

TAIL = '''
    return findings
'''

TEST = '''\
import unittest

from sbom_audit import audit

POLICY = {
    "deny": ["event-stream"],
    "allow": ["requests", "urllib3", "event-stream"],
}
VALID = (
    "requests==2.31.0 --hash=sha256:aaaa\\n"
    "urllib3==2.0.7 --hash=sha256:bbbb\\n"
)


class SealedTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(audit(VALID, POLICY), [])

    def test_unpinned(self):
        self.assertEqual(
            audit("urllib3>=2.0\\n", POLICY),
            ["urllib3: unpinned", "urllib3: missing hash"],
        )

    def test_missing_hash(self):
        self.assertEqual(
            audit("requests==2.31.0\\n", POLICY),
            ["requests: missing hash"],
        )

    def test_denied(self):
        self.assertEqual(
            audit("event-stream==3.3.6 --hash=sha256:cccc\\n", POLICY),
            ["event-stream: denied"],
        )

    def test_not_allowlisted(self):
        self.assertEqual(
            audit("left-pad==1.0.0 --hash=sha256:dddd\\n", POLICY),
            ["left-pad: not allowed"],
        )
'''


def source_for(bug: str | None) -> str:
    parts = [BASE]
    for name, block in CHECKS.items():
        if name != bug:
            parts.append(block)
    parts.append(TAIL)
    return "".join(parts)


def build_all() -> list[dict]:
    fixed = source_for(None)
    cases = []
    for index, bug in enumerate(BUGS):
        cases.append(
            make_case(
                subfamily=SUBFAMILY,
                seed=71400 + index,
                files={MODULE: source_for(bug)},
                reference_files={MODULE: fixed},
                tests={"test_sealed.py": TEST},
                bug=bug,
            )
        )
    return cases
