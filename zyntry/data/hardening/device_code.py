"""Device-code flow policy: client, tenant, network, risk, MFA, device, scopes."""

from __future__ import annotations

from .common import make_case

SUBFAMILY = "device_code_policy"
MODULE = "device_policy.py"
BUGS = (
    "skip_client",
    "skip_tenant",
    "skip_ip",
    "skip_risk",
    "skip_mfa",
    "skip_managed",
    "skip_compliant",
    "skip_scopes",
)

BASE = '''\
def _deny(reason):
    return {"allowed": False, "reason": reason}


def evaluate(request, policy, now):
'''

CHECKS = (
    (
        "skip_client",
        '''\
    if request.get("client_id") not in policy.get("allowed_client_ids", []):
        return _deny("client_not_allowed")
''',
    ),
    (
        "skip_tenant",
        '''\
    if request.get("tenant") in policy.get("blocked_tenants", []):
        return _deny("tenant_blocked")
''',
    ),
    (
        "skip_ip",
        '''\
    if request.get("ip") in policy.get("blocked_ips", []):
        return _deny("ip_blocked")
''',
    ),
    (
        "skip_risk",
        '''\
    if int(request.get("risk_level", 0)) > int(policy.get("max_risk", 100)):
        return _deny("risk_too_high")
''',
    ),
    (
        "skip_mfa",
        '''\
    if policy.get("require_mfa") and not request.get("mfa_completed"):
        return _deny("mfa_required")
''',
    ),
    (
        "skip_managed",
        '''\
    if policy.get("require_managed") and not request.get("device_managed"):
        return _deny("managed_device_required")
''',
    ),
    (
        "skip_compliant",
        '''\
    if policy.get("require_compliant") and not request.get("device_compliant"):
        return _deny("compliant_device_required")
''',
    ),
    (
        "skip_scopes",
        '''\
    allowed_scopes = set(policy.get("allowed_scopes", []))
    if any(scope not in allowed_scopes for scope in request.get("scopes", [])):
        return _deny("scope_not_allowed")
''',
    ),
)

TAIL = '''
    return {"allowed": True, "reason": "ok"}
'''

TEST_TEMPLATE = '''\
import unittest

from __STEM__ import evaluate

NOW = 1800000000
POLICY = {
    "allowed_client_ids": ["client-ok"],
    "blocked_tenants": ["tenant-blocked"],
    "blocked_ips": ["203.0.113.9"],
    "max_risk": 50,
    "require_mfa": True,
    "require_managed": True,
    "require_compliant": True,
    "allowed_scopes": ["read", "write"],
}
REQUEST = {
    "client_id": "client-ok",
    "tenant": "tenant-ok",
    "ip": "198.51.100.7",
    "risk_level": 10,
    "mfa_completed": True,
    "device_managed": True,
    "device_compliant": True,
    "scopes": ["read"],
}


def run(**overrides):
    request = dict(REQUEST)
    request.update(overrides)
    return evaluate(request, POLICY, NOW)


class SealedTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(run(), {"allowed": True, "reason": "ok"})

    def test_unknown_client(self):
        result = run(client_id="rogue")
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "client_not_allowed")

    def test_blocked_tenant(self):
        result = run(tenant="tenant-blocked")
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "tenant_blocked")

    def test_blocked_ip(self):
        result = run(ip="203.0.113.9")
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "ip_blocked")

    def test_high_risk(self):
        result = run(risk_level=90)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "risk_too_high")

    def test_missing_mfa(self):
        result = run(mfa_completed=False)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "mfa_required")

    def test_unmanaged_device(self):
        result = run(device_managed=False)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "managed_device_required")

    def test_non_compliant_device(self):
        result = run(device_compliant=False)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "compliant_device_required")

    def test_admin_scope(self):
        result = run(scopes=["read", "admin"])
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "scope_not_allowed")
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
