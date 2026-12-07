"""Executable security hardening cases.

Six subfamilies, each with a planted bug and sealed tests:

- oauth_validation: issuer, audience, expiry, not-before, revocation, alg, signature
- device_code_policy: client allowlist, tenant/IP block, risk, MFA, managed/compliant, scopes
- jwks_rotation: refresh on unknown kid, retired key rejection, expiry, signature
- dpop_binding: proof signature, htm/htu, iat, replay, access-token hash, cnf thumbprint
- sbom_policy: pinning, lockfile match, denylist, allowlist, duplicate conflict
- edge_patch: numeric version comparison, introduced/fixed ranges, KEV priority, unknown
"""

from __future__ import annotations

from . import device_code, dpop, edge_patch, jwks, oauth, sbom
from .common import FAMILY

SUBFAMILIES = (
    oauth.SUBFAMILY,
    device_code.SUBFAMILY,
    jwks.SUBFAMILY,
    dpop.SUBFAMILY,
    sbom.SUBFAMILY,
    edge_patch.SUBFAMILY,
)

_BUILDERS = {
    oauth.SUBFAMILY: oauth.build,
    device_code.SUBFAMILY: device_code.build,
    jwks.SUBFAMILY: jwks.build,
    dpop.SUBFAMILY: dpop.build,
    sbom.SUBFAMILY: sbom.build,
    edge_patch.SUBFAMILY: edge_patch.build,
}


def build_case(seed: int) -> dict:
    subfamily = SUBFAMILIES[seed % len(SUBFAMILIES)]
    return _BUILDERS[subfamily](seed)


def bug_names() -> dict[str, tuple[str, ...]]:
    return {
        oauth.SUBFAMILY: oauth.BUGS,
        device_code.SUBFAMILY: device_code.BUGS,
        jwks.SUBFAMILY: jwks.BUGS,
        dpop.SUBFAMILY: dpop.BUGS,
        sbom.SUBFAMILY: sbom.BUGS,
        edge_patch.SUBFAMILY: edge_patch.BUGS,
    }
