from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

ALLOWED_SCHEMES = frozenset({"rtmp", "rtmps", "srt", "udp"})

_BLOCKED_NETWORKS: list[ipaddress.IPv4Network] = [
    ipaddress.ip_network("127.0.0.0/8"),    # loopback
    ipaddress.ip_network("169.254.0.0/16"), # link-local
    ipaddress.ip_network("0.0.0.0/32"),     # unspecified
]


def validate_destination_url(url: str) -> str:
    """Check scheme whitelist and reject blocked IP ranges.

    RFC1918 addresses are allowed — local testing against a real stack is
    legitimate for a CLI tool. Only the ranges listed in CLAUDE.md are blocked.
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

    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        # Not a bare IP address — it's a hostname/domain, skip network check.
        return url

    for network in _BLOCKED_NETWORKS:
        if addr in network:
            raise ValueError(
                f"Destination address '{hostname}' is in a blocked range ({network}). "
                "Use a real remote endpoint."
            )

    return url
