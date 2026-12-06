"""Dependency validation tracker checker (standard library only, no cost).

Usage:  python -I tools/dependency_tracker.py [--tracker PATH] [--pyproject PATH] [--refresh]

Checks config/dependency-tracker.json against the zero-cost model and against pyproject.toml:
  * every dependency declared in pyproject.toml has a tracker entry;
  * every entry has the required fields, an allowed licence, cost "free" and a fallback;
  * weak-copyleft licences are only used by security tools run as a separate process;
  * entries have been verified within max_age_days;
  * rejected entries state a reason.
--refresh also reads PyPI metadata and reports licence drift (needs network; failures are warnings).

Exit code 0 = no errors (warnings allowed), 1 = errors found, 2 = tracker or pyproject unreadable.
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import re
import sys
import tomllib
import urllib.request
from pathlib import Path

REQUIRED = ("id", "name", "kind", "licence_spdx", "licence_class", "integration", "cost", "cost_basis",
            "source", "verified_on", "status", "fallback")
STATUSES = {"approved", "candidate", "rejected"}
_ALIASES = {"apache software license": "apache-2.0", "mit license": "mit", "bsd license": "bsd-3-clause"}


class TrackerError(RuntimeError):
    """The tracker or pyproject file cannot be read or parsed. Never carries file contents."""


def _load_json(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise TrackerError(f"cannot read tracker {path.name}: {type(exc).__name__}") from None
    if (
        not isinstance(doc, dict)
        or not isinstance(doc.get("entries"), list)
        or not all(isinstance(x, dict) for x in doc["entries"])
        or not isinstance(doc.get("policy"), dict)
    ):
        raise TrackerError(f"tracker {path.name} needs 'policy' and 'entries' (a list of objects)")
    return doc


def declared_dependencies(pyproject: Path) -> set[str]:
    """Normalised names of runtime and optional dependencies declared in pyproject.toml."""
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise TrackerError(f"cannot read {pyproject.name}: {type(exc).__name__}") from None
    project = data.get("project", {})
    specs = list(project.get("dependencies", []))
    for group in project.get("optional-dependencies", {}).values():
        specs.extend(group)
    return {_norm(re.split(r"[<>=!~;\[ ]", s, maxsplit=1)[0]) for s in specs if s.strip()}


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip().lower())


def validate(doc: dict, declared: set[str], today: dt.date) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Pure function: no I/O."""
    errors: list[str] = []
    warnings: list[str] = []
    policy = doc["policy"]
    allowed = set(policy.get("allowed_licences", []))
    weak = set(policy.get("weak_copyleft_licences", []))
    max_age = int(policy.get("max_age_days", 90))
    required_cost = policy.get("required_cost", "free")
    entries = doc["entries"]
    ids = [e.get("id") for e in entries]
    for dup in {i for i in ids if ids.count(i) > 1}:
        errors.append(f"duplicate id {dup}")
    tracked = {_norm(e.get("name", "")) for e in entries if e.get("status") != "rejected"}
    for missing in sorted(declared - tracked):
        errors.append(f"dependency '{missing}' is declared in pyproject.toml but has no tracker entry")
    for e in entries:
        who = f"{e.get('id', '?')} {e.get('name', '?')}"
        for field in REQUIRED:
            if not (isinstance(e.get(field), str) and e[field].strip()) and not (field == "licence_spdx" and e.get("status") == "rejected"):
                errors.append(f"{who}: missing '{field}'")
        status = e.get("status")
        if status not in STATUSES:
            errors.append(f"{who}: status must be one of {sorted(STATUSES)}")
            continue
        if status == "rejected":
            if not str(e.get("rejected_reason", "")).strip():
                errors.append(f"{who}: rejected entries need 'rejected_reason'")
            continue  # a rejected entry is not used, so licence and cost rules do not apply
        if e.get("cost") != required_cost:
            errors.append(f"{who}: cost is '{e.get('cost')}', policy requires '{required_cost}'")
        lic = e.get("licence_spdx", "")
        if lic in weak:
            if not (e.get("kind") == "security-tool" and e.get("integration") == "separate-process"):
                errors.append(f"{who}: weak-copyleft licence {lic} is only allowed for a security tool run as a separate process")
        elif lic not in allowed:
            errors.append(f"{who}: licence '{lic}' is not on the allowed list")
        try:
            age = (today - dt.date.fromisoformat(e.get("verified_on", ""))).days
        except (TypeError, ValueError):
            errors.append(f"{who}: verified_on is not an ISO date")
        else:
            if age > max_age:
                errors.append(f"{who}: last verified {age} days ago (limit {max_age}); re-verify")
            elif age < 0:
                errors.append(f"{who}: verified_on is in the future")
        if not e.get("fallback_licence_verified", False):
            warnings.append(f"{who}: fallback '{e.get('fallback')}' has not had its licence verified")
        if e.get("kind") == "security-tool" and e.get("status") == "candidate":
            warnings.append(f"{who}: candidate tool has not been installed or run here yet")
    return errors, warnings


def _pypi_licence(name: str) -> str | None:
    """Declared licence from PyPI metadata, normalised for comparison; None if unclear."""
    req = urllib.request.Request(f"https://pypi.org/pypi/{name}/json", headers={"User-Agent": "dependency-tracker"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed https host
        info = json.load(resp)["info"]
    for raw in (info.get("license_expression"), info.get("license")):
        if raw and len(raw) < 60:
            return raw.strip().lower()
    for cls in info.get("classifiers", []):
        if cls.startswith("License ::"):
            label = cls.split("::")[-1].strip().lower()
            return _ALIASES.get(label, label)
    return None


def refresh_drift(doc: dict) -> list[str]:
    """Compare tracked licences with PyPI now. Network failures become warnings, not crashes."""
    notes: list[str] = []
    for e in doc["entries"]:
        if e.get("status") == "rejected" or "pypi.org" not in e.get("source", ""):
            continue
        try:
            live = _pypi_licence(_norm(e["name"]))
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError) as exc:
            notes.append(f"{e['id']} {e['name']}: PyPI not reachable ({type(exc).__name__}); not compared")
            continue
        if live is None:
            notes.append(f"{e['id']} {e['name']}: PyPI declares no usable licence; check the project's LICENSE file")
        elif live != e["licence_spdx"].lower():
            notes.append(f"DRIFT {e['id']} {e['name']}: tracker says {e['licence_spdx']}, PyPI now says {live}")
    return notes


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tracker", type=Path, default=root / "config" / "dependency-tracker.json")
    ap.add_argument("--pyproject", type=Path, default=root / "pyproject.toml")
    ap.add_argument("--refresh", action="store_true", help="also compare licences with PyPI (needs network)")
    args = ap.parse_args(argv)
    try:
        doc = _load_json(args.tracker)
        declared = declared_dependencies(args.pyproject)
    except TrackerError as exc:
        print(f"ERROR: {exc}")
        return 2
    errors, warnings = validate(doc, declared, dt.date.today())
    drift = refresh_drift(doc) if args.refresh else []
    errors += [d for d in drift if d.startswith("DRIFT")]
    warnings += [d for d in drift if not d.startswith("DRIFT")]
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"{len(doc['entries'])} entries, {len(declared)} declared dependencies: {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
