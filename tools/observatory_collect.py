"""TOOL-COLLECT-001: The Observatory's network collector (a Bot): probe declared targets and authorised ranges.

Standard library only; plain TCP connects, no banner grabbing, no exploitation, no third-party scanner.
Writes observations for tools/entity_resolve.py and a coverage report that says what was NOT seen.

    python tools/observatory_collect.py --targets TARGETS.json [--observations OUT] [--coverage OUT]
                                       [--baseline PREVIOUS_OBSERVATIONS] [--workers 16] [--timeout 2.0] [--max-probes 20000]

Rules this tool enforces (they exist because earlier scans overstated what they had covered):
  * Only hosts and ranges the targets file lists under "authorised" are probed; anything else is refused and reported.
  * Every run ends with a reconciliation: targets declared = seen + not seen + refused + unresolved.
  * "complete" means every planned probe got an answer; it does NOT mean the estate is fully mapped.
    A closed or timed-out port proves nothing about the service (a firewall or the vantage point can hide it).
  * Port-to-protocol labels are hints, never identification. Undeclared hosts found by a sweep stay unclassified.
Nothing is written unless the whole run finished. Exit 0 complete and every expected target seen; 1 gaps found
(see the coverage report); 2 unreadable or malformed input (nothing written).
"""
import argparse
import datetime
import ipaddress
import json
import os
import socket
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

PORT_HINTS = {22: "ssh", 25: "smtp", 53: "dns", 80: "http", 443: "https", 3000: "http", 3306: "mysql",
              5432: "postgres", 6379: "redis", 8000: "http", 8080: "http", 8443: "https", 27017: "mongodb"}
LIMITS = ["Only declared targets and authorised sweep ranges were probed; anything else is invisible to this run.",
          "A closed or timed-out port is not proof that a service is down: firewalls and the vantage point can hide it.",
          "Protocols are guessed from the port number only and are hints, not identification.",
          "One vantage point: services reachable only from other networks are not seen."]


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_atomic(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _ports(value, where):
    if (not isinstance(value, list) or not value
            or not all(isinstance(p, int) and not isinstance(p, bool) and 0 < p < 65536 for p in value)):
        raise ValueError("%s: ports must be a non-empty list of integers 1-65535" % where)
    return sorted(set(value))


def validate(cfg):
    """Return (authorised hosts, authorised networks, targets, sweeps, expected); reject anything malformed."""
    if not isinstance(cfg, dict):
        raise ValueError("targets file must be a JSON object")
    auth = cfg.get("authorised")
    if not isinstance(auth, dict):
        raise ValueError("'authorised' (hosts and cidrs the owner has approved for scanning) is required")
    hosts = auth.get("hosts", [])
    cidrs = auth.get("cidrs", [])
    if not isinstance(hosts, list) or not isinstance(cidrs, list) or not all(isinstance(x, str) for x in hosts + cidrs):
        raise ValueError("authorised.hosts and authorised.cidrs must be lists of strings")
    nets = [ipaddress.ip_network(c, strict=False) for c in cidrs]
    targets, seen_ids = [], set()
    for t in cfg.get("targets", []):
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not isinstance(t.get("host"), str):
            raise ValueError("every target needs a string id and host")
        if t["id"] in seen_ids:
            raise ValueError("duplicate target id: " + t["id"])
        seen_ids.add(t["id"])
        if not isinstance(t.get("labels", {}), dict):
            raise ValueError("target %s: labels must be an object" % t["id"])
        targets.append(dict(t, ports=_ports(t.get("ports"), "target " + t["id"])))
    sweeps = []
    for s in cfg.get("sweeps", []):
        if not isinstance(s, dict) or not isinstance(s.get("cidr"), str):
            raise ValueError("every sweep needs a cidr string")
        net = ipaddress.ip_network(s["cidr"], strict=False)
        if not any(net.version == a.version and net.subnet_of(a) for a in nets):
            raise ValueError("sweep %s is outside the authorised ranges" % s["cidr"])
        sweeps.append((net, _ports(s.get("ports"), "sweep " + s["cidr"])))
    expected = cfg.get("expected", [])
    if not isinstance(expected, list) or not all(isinstance(x, str) for x in expected):
        raise ValueError("expected must be a list of target ids")
    return {h.lower() for h in hosts}, nets, targets, sweeps, expected


def resolve_host(host):
    """Return a sorted list of addresses, or None when the name does not resolve."""
    try:
        return sorted({ai[4][0] for ai in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)})
    except (OSError, UnicodeError):
        return None


def probe(job, timeout):
    """job = (key, address, port) -> (key, address, port, state); state is open / closed / timeout / error."""
    key, addr, port = job
    try:
        with socket.create_connection((addr, port), timeout=timeout):
            return key, addr, port, "open"
    except ConnectionRefusedError:
        return key, addr, port, "closed"
    except (socket.timeout, TimeoutError):
        return key, addr, port, "timeout"
    except OSError:
        return key, addr, port, "error"


def plan(cfg, max_probes):
    """Resolve and authorise everything first; return (jobs, refused, unresolved, sweep_hosts) without probing."""
    hosts, nets, targets, sweeps, expected = validate(cfg)
    jobs, refused, unresolved, declared_ips = [], [], [], set()
    for t in targets:
        addrs = resolve_host(t["host"])
        if addrs is None:
            unresolved.append(t["id"])
            continue
        ok = t["host"].lower() in hosts or all(any(ipaddress.ip_address(a) in n for n in nets) for a in addrs)
        if not ok:
            refused.append(t["id"])
            continue
        declared_ips.update(addrs)
        jobs.extend((("target", t["id"]), addrs[0], p) for p in t["ports"])
    sweep_planned = 0
    for net, ports in sweeps:
        sweep_planned += net.num_addresses * len(ports)
        if len(jobs) + sweep_planned > max_probes:
            raise ValueError("planned probes exceed --max-probes (%d); narrow the sweeps" % max_probes)
    if len(jobs) > max_probes:
        raise ValueError("planned probes exceed --max-probes (%d)" % max_probes)
    for net, ports in sweeps:
        addrs = list(net) if net.num_addresses <= 2 else list(net.hosts())
        jobs.extend((("sweep", str(a)), str(a), p) for a in addrs if str(a) not in declared_ips for p in ports)
    return jobs, refused, unresolved, targets, expected


def collect(cfg, workers, timeout, max_probes, baseline_ids=None):
    jobs, refused, unresolved, targets, expected = plan(cfg, max_probes)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda j: probe(j, timeout), jobs))
    counts = {"open": 0, "closed": 0, "timeout": 0, "error": 0}
    open_by = {}
    for key, addr, port, state in results:
        counts[state] += 1
        if state == "open":
            open_by.setdefault(key, []).append(port)
    observations, seen, not_seen = [], [], []
    for t in targets:
        if t["id"] in refused or t["id"] in unresolved:
            continue
        ports = sorted(open_by.get(("target", t["id"]), []))
        if not ports:
            not_seen.append(t["id"])
            continue
        seen.append(t["id"])
        observations.append({"id": t["id"], "name": t.get("name", t["id"]), "host": t["host"], "port": ports[0],
                             "ports_open": ports, "protocol": PORT_HINTS.get(ports[0]), "protocol_confidence": "port hint only",
                             "labels": t.get("labels", {}), "parent": t.get("parent"), "depends_on": t.get("depends_on", [])})
    undeclared = []
    for key in sorted(k for k in open_by if k[0] == "sweep"):
        ports = sorted(open_by[key])
        undeclared.append({"host": key[1], "ports_open": ports})
        observations.append({"id": "net:" + key[1], "name": key[1], "host": key[1], "port": ports[0], "ports_open": ports,
                             "protocol": PORT_HINTS.get(ports[0]), "protocol_confidence": "port hint only", "labels": {}})
    expected_missing = sorted(e for e in expected if e not in seen)
    accounted = len(seen) + len(not_seen) + len(refused) + len(unresolved)
    cov = {"scanned_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "vantage": socket.gethostname(), "targets_declared": len(targets), "targets_seen": sorted(seen),
           "targets_not_seen": sorted(not_seen), "targets_refused_unauthorised": sorted(refused),
           "targets_unresolved": sorted(unresolved), "expected_not_seen": expected_missing,
           "undeclared_hosts_found": undeclared, "probes_planned": len(jobs), "probes_done": len(results), "results": counts,
           "reconciled": accounted == len(targets),
           "complete": not refused and not unresolved and len(results) == len(jobs) and counts["error"] == 0,
           "limits": LIMITS}
    if baseline_ids is not None:
        now = {o["id"] for o in observations}
        cov["drift"] = {"appeared": sorted(now - baseline_ids), "disappeared": sorted(baseline_ids - now)}
    return observations, cov


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--targets", required=True)
    ap.add_argument("--observations")
    ap.add_argument("--coverage")
    ap.add_argument("--baseline")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--timeout", type=float, default=2.0)
    ap.add_argument("--max-probes", type=int, default=20000)
    a = ap.parse_args(argv)
    try:
        if not 1 <= a.workers <= 64 or not 0.1 <= a.timeout <= 30 or a.max_probes < 1:
            raise ValueError("--workers 1-64, --timeout 0.1-30, --max-probes >= 1")
        base = None
        if a.baseline:
            prev = load_json(a.baseline)
            if not isinstance(prev, list) or not all(isinstance(o, dict) and isinstance(o.get("id"), str) for o in prev):
                raise ValueError("baseline must be a list of observations with string ids")
            base = {o["id"] for o in prev}
        obs, cov = collect(load_json(a.targets), a.workers, a.timeout, a.max_probes, base)
        if a.observations:
            write_atomic(a.observations, obs)
        if a.coverage:
            write_atomic(a.coverage, cov)
    except (OSError, ValueError, KeyError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(json.dumps({k: cov[k] for k in ("targets_declared", "targets_seen", "targets_not_seen", "targets_refused_unauthorised",
                                          "targets_unresolved", "expected_not_seen", "probes_planned", "probes_done", "results",
                                          "reconciled", "complete")}, indent=1))
    return 0 if cov["complete"] and cov["reconciled"] and not cov["expected_not_seen"] else 1


if __name__ == "__main__":
    sys.exit(main())
