"""Dependency pinning and SBOM policy checks."""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "sbom_policy"
MODULE = "sbom.py"
BUGS = (
    "allow_unpinned",
    "ignore_lock",
    "ignore_denied",
    "ignore_allowed",
    "ignore_conflict",
)

BASE = '''\
import re


LINE = re.compile(r"^([A-Za-z0-9_.-]+)\\s*(==|>=|<=|~=|>|<)?\\s*([^\\s;]+)?")


def check_requirements(text, lock, denied=None, allowed=None):
    denied = set(denied or ())
    allowed = set(allowed or ())
    violations = []
    seen = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = LINE.match(line)
        if not match:
            violations.append({"package": line, "reason": "malformed"})
            continue
        name, operator, version = match.group(1), match.group(2), match.group(3)
'''

CHECKS = (
    (
        "allow_unpinned",
        '''\
        if operator != "==" or not version:
            violations.append({"package": name, "reason": "unpinned"})
            continue
''',
    ),
    (
        "ignore_lock",
        '''\
        if lock.get(name) != version:
            violations.append({"package": name, "reason": "lock_mismatch"})
''',
    ),
    (
        "ignore_denied",
        '''\
        if (name, version) in denied:
            violations.append({"package": name, "reason": "denied"})
''',
    ),
    (
        "ignore_allowed",
        '''\
        if allowed and name not in allowed:
            violations.append({"package": name, "reason": "not_allowed"})
''',
    ),
    (
        "ignore_conflict",
        '''\
        previous = seen.get(name)
        if previous is not None and previous != version:
            violations.append({"package": name, "reason": "conflict"})
        seen[name] = version
''',
    ),
)

TAIL = '''
    return violations
'''

TEST_TEMPLATE = '''\
import unittest

from __STEM__ import check_requirements

TEXT = "requests==2.31.0\\ncryptography==50.0.1\\n"
LOCK = {"requests": "2.31.0", "cryptography": "50.0.1"}
ALLOWED = {"requests", "cryptography", "flask", "django"}


def reasons(violations):
    return {item["reason"] for item in violations}


class SealedTests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(check_requirements(TEXT, LOCK, set(), ALLOWED), [])

    def test_unpinned(self):
        result = check_requirements("flask>=2.0\\n", LOCK, set(), ALLOWED)
        self.assertIn("unpinned", reasons(result))

    def test_lock_mismatch(self):
        result = check_requirements("requests==2.32.0\\n", LOCK, set(), ALLOWED)
        self.assertIn("lock_mismatch", reasons(result))

    def test_denied(self):
        result = check_requirements(
            "django==4.2.0\\n", LOCK, {("django", "4.2.0")}, ALLOWED
        )
        self.assertIn("denied", reasons(result))

    def test_not_allowed(self):
        result = check_requirements("rogue==1.0\\n", LOCK, set(), ALLOWED)
        self.assertIn("not_allowed", reasons(result))

    def test_conflict(self):
        result = check_requirements(
            "requests==2.31.0\\nrequests==2.32.0\\n", LOCK, set(), ALLOWED
        )
        self.assertIn("conflict", reasons(result))

    def test_malformed(self):
        result = check_requirements("!!!\\n", LOCK, set(), ALLOWED)
        self.assertIn("malformed", reasons(result))
'''


def source_for(bug: str | None) -> str:
    parts = [BASE]
    for name, block in CHECKS:
        if name != bug:
            parts.append(block)
    parts.append(TAIL)
    return "".join(parts)


def build(seed: int) -> dict:
    bug = BUGS[seed % len(BUGS)]
    fixed = source_for(None)
    buggy = source_for(bug)
    tests = {
        "test_sealed.py": TEST_TEMPLATE.replace("__STEM__", MODULE[:-3]).replace(
            "__SEED__", str(seed)
        )
    }
    return make_case(
        subfamily=SUBFAMILY,
        seed=seed,
        module=MODULE,
        buggy=buggy,
        fixed=fixed,
        tests=tests,
        bug=bug,
    )
