from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

ALLOWED_SCHEMES = frozenset({"rtmp", "rtmps", "srt", "udp"})

# Loopback (127.x) and RFC1918 are intentionally NOT blocked — pushing to a
# local ffplay receiver or a LAN ingest is a normal CLI testing workflow.
# Only block addresses that are never a valid unicast destination:
#   169.254.0.0/16 — link-local (always a misconfiguration for a push dest)
#   0.0.0.0/32    — unspecified / any-interface (not a real destination)
_BLOCKED_NETWORKS: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = [
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("0.0.0.0/32"),
]

# Sentinel hostname fragment written into preset YAMLs. If a user runs
# `mockfeed push --preset <name>` without providing --destination, the preset's
# sentinel value reaches here and produces a clear error instead of a confusing
# connection failure.
_SENTINEL_FRAGMENT = "replace-me"


def validate_destination_url(url: str) -> None:
    """Check scheme whitelist, sentinel hosts, and blocked IP ranges.

    Loopback (127.0.0.0/8) and private (RFC1918) addresses are allowed —
    local and LAN testing are legitimate use cases for a CLI tool.
    """
    parsed = urlparse(url)

    if parsed.scheme not in ALLOWED_SCHEMES:
        raise ValueError(
            f"Destination scheme '{parsed.scheme or '(none)'}' is not allowed. "
            f"Allowed: {', '.join(sorted(ALLOWED_SCHEMES))}."
        )

    hostname = parsed.hostname
    if not hostname:
        raise ValueError(f"Destination URL has no hostname: '{url}'.")

    if _SENTINEL_FRAGMENT in hostname.lower():
        raise ValueError(
            "This destination looks like a preset sentinel. "
            "Provide --destination with your real endpoint."
        )

    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        # Not a bare IP address — it's a hostname/domain, skip network check.
        return

    for network in _BLOCKED_NETWORKS:
        if addr in network:
            raise ValueError(f"Destination address '{hostname}' is in a blocked range ({network}).")
