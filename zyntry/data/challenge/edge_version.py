"""Edge patch decisions with semantic versions and pre-releases.

The training edge-patch family compares simple numeric versions.  This family
adds pre-release ordering (2.0.0-rc1 is older than 2.0.0) and an introduced
range, which is common in CVE advisories.
"""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "edge_semver"
MODULE = "edge_version.py"
BUGS = ("string_compare", "ignore_prerelease")

FIXED = '''\
def _version_key(version: str):
    version = version.split("+", 1)[0]
    core, _, pre = version.partition("-")
    numbers = tuple(int(part) for part in core.split("."))
    numbers = numbers + (0,) * (4 - len(numbers))
    if pre:
        pre_key = (0, tuple((0, int(part)) if part.isdigit() else (1, part) for part in pre.split(".")))
    else:
        pre_key = (1, ())
    return numbers, pre_key


def needs_patch(version: str, fixed: str, introduced: str = "0.0.0") -> bool:
    current = _version_key(version)
    return current < _version_key(fixed) and current >= _version_key(introduced)
'''

STRING_COMPARE = '''\
def needs_patch(version: str, fixed: str, introduced: str = "0.0.0") -> bool:
    return version < fixed
'''

IGNORE_PRERELEASE = '''\
def _version_key(version: str):
    version = version.split("+", 1)[0]
    core = version.split("-", 1)[0]
    numbers = tuple(int(part) for part in core.split("."))
    numbers = numbers + (0,) * (4 - len(numbers))
    return numbers, (1, ())


def needs_patch(version: str, fixed: str, introduced: str = "0.0.0") -> bool:
    current = _version_key(version)
    return current < _version_key(fixed) and current >= _version_key(introduced)
'''

TEST = '''\
import unittest

from edge_version import needs_patch


class SealedTests(unittest.TestCase):
    def test_vulnerable(self):
        self.assertTrue(needs_patch("1.9.0", "2.0.0"))

    def test_fixed(self):
        self.assertFalse(needs_patch("2.0.0", "2.0.0"))

    def test_newer_major(self):
        self.assertFalse(needs_patch("10.0.0", "9.0.0"))

    def test_prerelease_is_older(self):
        self.assertTrue(needs_patch("2.0.0-rc1", "2.0.0"))

    def test_below_introduced(self):
        self.assertFalse(needs_patch("0.9.0", "2.0.0", introduced="1.0.0"))

    def test_inside_introduced_range(self):
        self.assertTrue(needs_patch("1.5.0", "2.0.0", introduced="1.0.0"))
'''


def files_for(bug: str) -> dict[str, str]:
    if bug == "string_compare":
        return {MODULE: STRING_COMPARE}
    if bug == "ignore_prerelease":
        return {MODULE: IGNORE_PRERELEASE}
    raise SystemExit(f"unknown bug: {bug}")


def build_all() -> list[dict]:
    cases = []
    for index, bug in enumerate(BUGS):
        cases.append(
            make_case(
                subfamily=SUBFAMILY,
                seed=71500 + index,
                files=files_for(bug),
                reference_files={MODULE: FIXED},
                tests={"test_sealed.py": TEST},
                bug=bug,
            )
        )
    return cases
