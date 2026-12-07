"""Edge-appliance patch assessment with numeric version ordering and KEV priority."""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "edge_patch"
MODULE = "patch.py"
BUGS = (
    "unknown_patched",
    "never_vulnerable",
    "string_compare",
    "inclusive_fixed",
    "ignore_kev",
)

BASE = '''\
def _parse(version):
    text = str(version).replace("R", ".").strip()
    if not text:
        return None
    parts = text.split(".")
    result = []
    for part in parts:
        if not part.isdigit():
            return None
        result.append(int(part))
    return tuple(result)


def assess(version, advisories):
    parsed = _parse(version)
'''

TEST_TEMPLATE = '''\
import unittest

from __STEM__ import assess

ADVISORY = {
    "cve": "CVE-2026-104935",
    "introduced": "22.8.0.0",
    "fixed": "22.8.2.5",
    "kev": True,
}
ADVISORIES = [ADVISORY]


class SealedTests(unittest.TestCase):
    def test_vulnerable_and_kev(self):
        result = assess("22.8R2.4", ADVISORIES)
        self.assertEqual(result["status"], "vulnerable")
        self.assertEqual(result["cve"], "CVE-2026-104935")
        self.assertEqual(result["priority"], "critical")

    def test_exact_fixed_version(self):
        self.assertEqual(assess("22.8R2.5", ADVISORIES)["status"], "patched")

    def test_numeric_order_not_lexicographic(self):
        self.assertEqual(assess("22.8.10.0", ADVISORIES)["status"], "patched")

    def test_newer_version(self):
        self.assertEqual(assess("25.1.2.2", ADVISORIES)["status"], "patched")

    def test_below_introduced(self):
        self.assertEqual(assess("22.7.9.9", ADVISORIES)["status"], "patched")

    def test_unknown_version(self):
        self.assertEqual(assess("latest", ADVISORIES)["status"], "unknown")
'''


def source_for(bug: str | None) -> str:
    if bug == "unknown_patched":
        unknown = '''\
    if parsed is None:
        return {"status": "patched", "cve": None, "priority": None}
'''
    else:
        unknown = '''\
    if parsed is None:
        return {"status": "unknown", "cve": None, "priority": None}
'''

    if bug == "never_vulnerable":
        vulnerable = '''\
    return {"status": "patched", "cve": None, "priority": None}
'''
    else:
        if bug == "string_compare":
            condition = (
                'advisory.get("introduced", "0") <= version < advisory.get("fixed", "")'
            )
        elif bug == "inclusive_fixed":
            condition = "introduced <= parsed <= fixed"
        else:
            condition = "introduced <= parsed < fixed"
        if bug == "ignore_kev":
            priority = '            priority = "high"\n'
        else:
            priority = (
                '            priority = "critical" if advisory.get("kev") else "high"\n'
            )
        vulnerable = (
            "    for advisory in advisories:\n"
            '        fixed = _parse(advisory.get("fixed", ""))\n'
            '        introduced = _parse(advisory.get("introduced", "0"))\n'
            "        if fixed is None or introduced is None:\n"
            "            continue\n"
            f"        if {condition}:\n"
            f"{priority}"
            '            return {"status": "vulnerable", "cve": advisory["cve"], "priority": priority}\n'
            '    return {"status": "patched", "cve": None, "priority": None}\n'
        )

    return BASE + unknown + vulnerable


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
