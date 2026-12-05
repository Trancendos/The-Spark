import socket

import pytest

from spark.fleet.ssrf import TargetRejected, blocked_reason, validate_target


def fake(*addrs):
    """Resolver stub returning the given addresses, like getaddrinfo."""
    def resolver(host, port, type=0):
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in addrs]
    return resolver


def test_compose_service_name_with_private_ip_is_allowed():
    t = validate_target("http://notifications:8008/health", resolver=fake("172.28.0.9"))
    assert t.pinned_ip == "172.28.0.9" and t.port == 8008 and t.hostname == "notifications"


def test_mixed_public_and_loopback_records_are_rejected():
    # The rebinding shape: one benign record next to a blocked one.
    with pytest.raises(TargetRejected, match="loopback"):
        validate_target("http://evil.example/", resolver=fake("93.184.216.34", "127.0.0.1"))


@pytest.mark.parametrize("addr,reason", [
    ("127.0.0.2", "loopback"), ("::1", "loopback"), ("169.254.169.254", "link-local"),
    ("fe80::1", "link-local"), ("0.0.0.0", "unspecified"), ("224.0.0.1", "multicast"),
    ("::ffff:127.0.0.1", "loopback"), ("fd00:ec2::254", "blocked-network"),
    ("100.100.100.200", "blocked-network"),
])
def test_blocked_addresses(addr, reason):
    assert blocked_reason(addr) == reason


@pytest.mark.parametrize("host", ["2130706433", "0x7f.1", "127.1"])
def test_numeric_loopback_spellings_are_caught_by_the_real_resolver(host):
    # ipaddress.ip_address() rejects all three as "not an IP", so a literal-only
    # check lets them through; the OS resolver maps each to 127.0.0.1.
    with pytest.raises(ValueError):
        __import__("ipaddress").ip_address(host)
    with pytest.raises(TargetRejected, match="loopback"):
        validate_target(f"http://{host}:8000/")


_CREDENTIAL_URL = "http://user:pw@host/"  # pragma: allowlist secret - deliberate bad URL, asserted to be rejected


@pytest.mark.parametrize("url", ["ftp://x/", "file:///etc/passwd", "gopher://x/", _CREDENTIAL_URL, "http://", "http://host:99999/"])
def test_bad_urls_rejected(url):
    with pytest.raises(TargetRejected):
        validate_target(url, resolver=fake("93.184.216.34"))


def test_unresolvable_host_rejected():
    def boom(*a, **k):
        raise socket.gaierror("nope")
    with pytest.raises(TargetRejected, match="unresolvable"):
        validate_target("http://nowhere.invalid/", resolver=boom)


def test_private_blocked_when_internet_facing():
    with pytest.raises(TargetRejected, match="private"):
        validate_target("http://intranet/", resolver=fake("10.0.0.5"), allow_private=False)


def test_error_message_never_echoes_url():
    with pytest.raises(TargetRejected) as exc:
        validate_target("http://secret-token@host/", resolver=fake("93.184.216.34"))
    assert "secret-token" not in str(exc.value)


def test_pinned_netloc_brackets_ipv6():
    t = validate_target("http://h:9/", resolver=fake("2606:4700::1"))
    assert t.pinned_netloc() == "[2606:4700::1]:9"


@pytest.mark.parametrize("addr", ["100.64.0.1", "100.127.255.254", "10.0.0.5", "192.168.1.1"])
def test_internet_facing_mode_blocks_cgnat_and_private(addr):
    assert blocked_reason(addr, allow_private=False) == "private"
    assert blocked_reason("93.184.216.34", allow_private=False) is None


@pytest.mark.parametrize("addr,reason", [("64:ff9b::7f00:1", "loopback"), ("2002:7f00:1::", "loopback")])
def test_nat64_and_6to4_embedded_ipv4_is_judged(addr, reason):
    assert blocked_reason(addr) == reason
    assert blocked_reason("64:ff9b::a00:1", allow_private=False) == "private"


def test_ipv6_exclusion_applies_to_an_embedded_ipv4_address():
    import ipaddress

    from spark.fleet.ssrf import blocked_reason

    assert blocked_reason("::ffff:93.184.216.34", extra_blocked=[ipaddress.ip_network("::ffff:93.184.216.34/128")]) == "blocked-network"
    assert blocked_reason("::ffff:93.184.216.34") is None
