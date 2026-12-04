"""FN-FLEET-SSRF-001 - resolve-and-pin SSRF target validation.

Standard library only, so it can be vendored into any worker (for example
Tranc3's health-aggregator) without importing The Spark.

Why resolution rather than literal checks: ``ipaddress.ip_address()`` only
parses canonical dotted-quad / IPv6 text. The OS resolver also accepts decimal
(``2130706433``), hex (``0x7f.1``) and short (``127.1``) spellings, all of which
reach 127.0.0.1. A guard that inspects only the literal hostname lets those
through, and says nothing about DNS names that resolve to a blocked address
(including names with *mixed* public and blocked records - the DNS-rebinding
shape). This module resolves first, then judges every address returned.

Private (RFC 1918 / ULA) addresses are allowed by default because compose
service names such as ``http://notifications:8008`` legitimately resolve to
them. Pass ``allow_private=False`` for internet-facing callers.
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlsplit

Resolver = Callable[..., list]

# Cloud metadata endpoints that are not covered by is_link_local alone.
_EXTRA_BLOCKED = tuple(
    ipaddress.ip_network(n)
    for n in (
        "169.254.169.254/32",  # AWS / GCP / Azure IPv4 metadata (also link-local)
        "fd00:ec2::254/128",  # AWS IPv6 metadata (ULA, so is_private would allow it)
        "100.100.100.200/32",  # Alibaba Cloud metadata
    )
)


class TargetRejected(ValueError):
    """Raised when a URL must not be fetched. The message never echoes the URL."""


@dataclass(frozen=True)
class PinnedTarget:
    scheme: str
    hostname: str
    port: int
    ips: tuple[str, ...]

    @property
    def pinned_ip(self) -> str:
        return self.ips[0]

    def pinned_netloc(self) -> str:
        ip = self.pinned_ip
        host = f"[{ip}]" if ":" in ip else ip
        return f"{host}:{self.port}"


_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_SIX_TO_FOUR = ipaddress.ip_network("2002::/16")


def _unwrap(ip: ipaddress.IPv4Address | ipaddress.IPv6Address):
    """Return the IPv4 address an IPv6 address embeds (::ffff:a.b.c.d, NAT64, 6to4), else ``ip``."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip in _NAT64:
            return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if ip in _SIX_TO_FOUR:
            return ipaddress.IPv4Address((int(ip) >> 80) & 0xFFFFFFFF)
    return ip


def blocked_reason(
    raw_ip: str, *, allow_private: bool = True, extra_blocked: Iterable = ()
) -> str | None:
    """Return why ``raw_ip`` is not an acceptable target, or None if it is."""
    try:
        original = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    except ValueError:
        return "unparseable-address"
    ip = _unwrap(original)
    if ip.is_loopback:
        return "loopback"
    if ip.is_link_local:
        return "link-local"
    if ip.is_unspecified:
        return "unspecified"
    if ip.is_multicast:
        return "multicast"
    if ip.is_reserved:
        return "reserved"
    for net in (*_EXTRA_BLOCKED, *extra_blocked):
        # Check the address as given and as unwrapped, so an exclusion written for either form applies.
        if any(candidate.version == net.version and candidate in net for candidate in (original, ip)):
            return "blocked-network"
    if not allow_private and (ip.is_private or not ip.is_global):
        return "private"  # also covers 100.64.0.0/10 (carrier-grade NAT), which is neither private nor global
    return None


def validate_target(
    url: str,
    *,
    resolver: Resolver = socket.getaddrinfo,
    allow_private: bool = True,
    extra_blocked: Iterable = (),
) -> PinnedTarget:
    """Resolve ``url`` and reject it if ANY returned address is blocked.

    Returns a :class:`PinnedTarget`. Callers should connect to ``pinned_ip`` and
    send the original hostname in ``Host`` / SNI, and call this again on every
    poll rather than caching the result, so a record that changes later is caught.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise TargetRejected("malformed-url") from None
    if parts.scheme not in ("http", "https"):
        raise TargetRejected("scheme-not-allowed")
    if parts.username is not None or parts.password is not None:
        raise TargetRejected("credentials-in-url")
    hostname = parts.hostname
    if not hostname:
        raise TargetRejected("missing-host")
    port = port or (443 if parts.scheme == "https" else 80)

    try:
        infos = resolver(hostname, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        raise TargetRejected("unresolvable-host") from None

    ips: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in ips:
            ips.append(addr)
    if not ips:
        raise TargetRejected("no-addresses")
    for addr in ips:
        reason = blocked_reason(addr, allow_private=allow_private, extra_blocked=extra_blocked)
        if reason:
            raise TargetRejected(f"blocked-address:{reason}")
    return PinnedTarget(parts.scheme, hostname.lower(), port, tuple(ips))
