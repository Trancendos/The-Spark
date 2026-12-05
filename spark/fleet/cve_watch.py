"""FN-FLEET-CVE-001 - free, keyless CVE watch (OSV.dev + CISA KEV) with offline cache.

Modes (every Spark AI component must support all three):
  offline       cache only; never touches the network; results flagged stale
  local_online  network allowed, cache refreshed
  web           same as local_online, intended for the hosted deployment

Sources, both free and unauthenticated:
  POST https://api.osv.dev/v1/querybatch        (component -> advisory ids)
  GET  https://api.osv.dev/v1/vulns/{id}        (advisory -> CVE aliases)
  GET  https://www.cisa.gov/.../known_exploited_vulnerabilities.json
An advisory whose CVE alias is in KEV is "act-now"; everything else "scheduled".
Fetching is injected so the module is testable without a network.
"""
from __future__ import annotations


import json
import os
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Callable, Iterable


def _safe_exists(path: Path) -> bool:
    """Exists, or False when the path cannot be inspected (this domain may not import spark.core)."""
    try:
        return path.exists()
    except OSError:
        return False

OSV_BATCH = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
BATCH_SIZE = 500
MAX_PAGES = 5

# fetch(method, url, body) -> parsed JSON. Default uses httpx (already a Spark dependency).
Fetch = Callable[[str, str, dict | None], dict]


def default_fetch(method: str, url: str, body: dict | None = None) -> dict:
    import httpx

    resp = httpx.request(method, url, json=body, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


@dataclass(frozen=True)
class Component:
    ecosystem: str  # OSV ecosystem name, e.g. PyPI, npm, Maven, Go
    name: str
    version: str


@dataclass(frozen=True)
class CveFinding:
    ecosystem: str
    name: str
    version: str
    advisory_id: str
    cve_ids: tuple[str, ...]
    kev: bool
    priority: str  # act-now | scheduled
    stale: bool = False


class Cache:
    """Tiny JSON cache so offline mode has something to serve."""

    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None
        self.data = {"components": {}, "aliases": {}, "kev": {"ids": [], "fetched_at": 0}}
        if self.path and _safe_exists(self.path):
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    for key, default in self.data.items():
                        if isinstance(loaded.get(key), type(default)):  # ignore a wrongly-shaped section
                            self.data[key] = loaded[key]
            except (OSError, ValueError):
                pass  # unreadable or corrupt cache: start empty; the next save() rewrites it

    def save(self) -> None:
        if self.path:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
                tmp.write_text(json.dumps(self.data, sort_keys=True), encoding="utf-8")
                os.replace(tmp, self.path)  # atomic: an interrupted save never leaves a truncated cache
            except OSError:
                pass  # the cache is an optimisation; a read-only disk must not fail a scan


def _key(c: Component) -> str:
    return f"{c.ecosystem}|{c.name}|{c.version}"


def fetch_kev(fetch: Fetch) -> set[str]:
    return {v["cveID"] for v in fetch("GET", KEV_URL, None).get("vulnerabilities", [])}


def query_osv(components: list[Component], fetch: Fetch) -> dict[str, list[str]]:
    """Return {component_key: [advisory ids]}, following OSV pagination."""
    out: dict[str, list[str]] = {}
    for start in range(0, len(components), BATCH_SIZE):
        chunk = components[start : start + BATCH_SIZE]
        queries = [{"package": {"name": c.name, "ecosystem": c.ecosystem}, "version": c.version} for c in chunk]
        resp = fetch("POST", OSV_BATCH, {"queries": queries})
        results = resp.get("results", [])
        if len(results) != len(chunk):
            # A short answer must never read as "no vulnerabilities" for the components it omitted.
            raise RuntimeError(f"OSV returned {len(results)} results for {len(chunk)} queries")
        for query, comp, res in zip(queries, chunk, results):
            ids = [v["id"] for v in res.get("vulns", [])]
            token, pages = res.get("next_page_token"), 0
            while token and pages < MAX_PAGES:
                more = fetch("POST", OSV_BATCH, {"queries": [{**query, "page_token": token}]})
                r0 = (more.get("results") or [{}])[0]
                ids += [v["id"] for v in r0.get("vulns", [])]
                token, pages = r0.get("next_page_token"), pages + 1
            out[_key(comp)] = sorted(set(ids))
    return out


def scan(
    components: Iterable[Component],
    *,
    mode: str = "local_online",
    fetch: Fetch = default_fetch,
    cache: Cache | None = None,
) -> list[CveFinding]:
    if mode not in ("offline", "local_online", "web"):
        raise ValueError(f"unknown mode {mode!r}")
    comps = list(components)
    cache = cache or Cache(None)
    offline = mode == "offline"
    kev_unavailable = False

    if offline:
        advisories = {_key(c): cache.data["components"].get(_key(c), []) for c in comps}
        kev = set(cache.data["kev"]["ids"])
    else:
        advisories = query_osv(comps, fetch)
        cache.data["components"].update(advisories)
        try:
            kev = fetch_kev(fetch)
            cache.data["kev"] = {"ids": sorted(kev), "fetched_at": time.time()}
        except Exception:  # noqa: BLE001 - KEV is an enrichment; fall back to the last cached set
            kev = set(cache.data["kev"]["ids"])
            kev_unavailable = True  # exploitation status could not be refreshed: every result is stale

    findings: list[CveFinding] = []
    for c in comps:
        for adv in advisories.get(_key(c), []):
            aliases = cache.data["aliases"].get(adv)
            alias_unavailable = False
            if aliases is None and not offline:
                try:
                    aliases = fetch("GET", OSV_VULN + adv, None).get("aliases", [])
                    cache.data["aliases"][adv] = aliases
                except Exception:  # noqa: BLE001 - alias lookup is best-effort
                    aliases = []
                    alias_unavailable = True
            cves = tuple(sorted({a for a in (aliases or []) if a.startswith("CVE-")} | ({adv} if adv.startswith("CVE-") else set())))
            is_kev = any(cve in kev for cve in cves)
            findings.append(CveFinding(c.ecosystem, c.name, c.version, adv, cves, is_kev, "act-now" if is_kev else "scheduled", stale=offline or kev_unavailable or alias_unavailable))
    cache.save()
    return sorted(findings, key=lambda f: (f.priority != "act-now", f.name, f.advisory_id))


def to_dicts(findings: list[CveFinding]) -> list[dict]:
    return [asdict(f) for f in findings]
