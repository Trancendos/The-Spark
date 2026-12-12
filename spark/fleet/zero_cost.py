"""FN-FLEET-ZEROCOST-001 - provider-agnostic zero-cost guard.

Owner rule (2026-12-05): every solution is zero cost, not one vendor. This module checks
two things with no provider SDK and no credentials:

1. the inventory (config/zero-cost-inventory.json): every solution has evidence of being free,
   a fallback, and - if its free tier can bill on overage - a hard cap or a working alert;
2. a snapshot of what a provider actually holds (a read-only export, see ``Snapshot`` below):
   any billable resource, paid subscription, untracked provider or unexpected resource type.

Run ``python -m spark.fleet.zero_cost [--snapshot FILE] [--strict]``.
Exit code: 0 no errors, 1 errors, 2 unreadable input.

Snapshot file: a JSON list of {"provider", "resource_type", "resource_id", "billable" (true/false/null),
"monthly_cost_usd" (number/null), "observed_on" (ISO date)}. Produce it from any provider's
free read-only CLI or MCP connector; this module never holds a provider credential.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from spark.fleet.ledger import Finding

DEFAULT_INVENTORY = Path(__file__).resolve().parent.parent.parent / "config" / "zero-cost-inventory.json"
COST_STATUSES = {"verified-free", "free-tier-with-overage-risk", "unverified", "paid", "approved-exception"}
EVIDENCE_GRADES_FREE = ("primary", "secondary", "owner-stated")
EXCEPTION_FIELDS = ("approved_by", "approved_on", "amount", "term_months", "review_by", "covers")
REQUIRED = ("id", "name", "provider", "category", "cost_status", "evidence", "fallback")


class ZeroCostConfigError(RuntimeError):
    """The inventory or a snapshot cannot be read or is the wrong shape. Never carries file contents."""


def _read_json(path: Path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ZeroCostConfigError(f"cannot read {what} {Path(path).name}: {type(exc).__name__}") from None


def load_inventory(path: Path | str | None = None) -> dict:
    doc = _read_json(path or DEFAULT_INVENTORY, "inventory")
    if (
        not isinstance(doc, dict)
        or not isinstance(doc.get("solutions"), list)
        or not all(isinstance(x, dict) for x in doc["solutions"])
        or not isinstance(doc.get("policy"), dict)
    ):
        raise ZeroCostConfigError("inventory needs 'policy' and 'solutions' (a list of objects)")
    return doc


def load_snapshot(path: Path | str) -> list[dict]:
    doc = _read_json(path, "snapshot")
    if not isinstance(doc, list) or not all(isinstance(x, dict) for x in doc):
        raise ZeroCostConfigError("snapshot must be a JSON list of objects")
    return doc


def _age(iso: str, today: date) -> int | None:
    try:
        return (today - date.fromisoformat(iso)).days
    except (ValueError, TypeError):
        return None


def validate_inventory(inv: dict, *, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    policy = inv["policy"]
    max_age = int(policy.get("max_age_days", 90))
    findings: list[Finding] = []
    seen: set = set()

    def add(code, sev, subject, detail):
        findings.append(Finding(code, sev, subject, detail))

    for s in inv["solutions"]:
        sid = str(s.get("id", "?"))
        subject = f"{sid} {s.get('name', '?')}"
        if sid in seen:
            add("E_DUPLICATE_ID", "error", subject, "duplicate id")
        seen.add(sid)
        for field in REQUIRED:
            if field not in s or s[field] in ("", None):
                add("E_MISSING_FIELD", "error", subject, f"missing '{field}'")
        status = s.get("cost_status")
        if status not in COST_STATUSES:
            add("E_BAD_STATUS", "error", subject, f"cost_status must be one of {sorted(COST_STATUSES)}")
            continue
        cost = s.get("monthly_cost_usd")
        paid_like = status == "paid" or (isinstance(cost, (int, float)) and cost > 0)
        if status == "approved-exception":
            exc = s.get("exception")
            if not isinstance(exc, dict) or any(not exc.get(f) for f in EXCEPTION_FIELDS):
                add("E_EXCEPTION_INCOMPLETE", "error", subject, f"approved-exception needs an 'exception' with {', '.join(EXCEPTION_FIELDS)}")
            else:
                left = _age(exc["review_by"], today)
                if left is None:
                    add("E_EXCEPTION_DATE", "error", subject, "exception review_by is not an ISO date")
                elif left > 0:
                    add("E_EXCEPTION_EXPIRED", "error", subject, f"exception review date passed {left} days ago; re-approve or remove")
                else:
                    add("W_APPROVED_EXCEPTION", "warn", subject, f"deliberate paid exception ({exc['amount']}), covers {exc['covers']}, approved by {exc['approved_by']}; review by {exc['review_by']}")
        elif paid_like:
            mit = s.get("mitigation")
            if isinstance(mit, dict) and mit.get("status") == "open" and mit.get("review_by") and mit.get("goal"):
                add("W_PAID_MITIGATING", "warn", subject, f"paid; open mitigation to reach zero cost: {mit['goal']} (review by {mit['review_by']})")
            else:
                add("E_PAID_SOLUTION", "error", subject, "paid solution with no approved exception and no open mitigation; breaks the zero-cost model")
        if status == "unverified":
            add("W_COST_UNVERIFIED", "warn", subject, "no evidence that this is on a free plan; add a plan page, an invoice showing zero or a billing export")
        if status == "verified-free":
            if cost != 0:
                add("E_FREE_WITHOUT_ZERO", "error", subject, "verified-free requires monthly_cost_usd = 0")
            grade = (s.get("evidence") or {}).get("grade")
            if grade not in EVIDENCE_GRADES_FREE:
                add("E_FREE_WITHOUT_EVIDENCE", "error", subject, f"verified-free requires evidence of grade {' or '.join(EVIDENCE_GRADES_FREE)}")
            elif grade == "owner-stated":
                add("W_OWNER_STATED_ONLY", "warn", subject, "free on the owner's statement only; confirm with a plan page or an invoice showing zero when convenient")
        if status == "free-tier-with-overage-risk" and s.get("in_use") is not False:
            if not s.get("hard_cap_available") and not s.get("alert_configured"):
                add("E_OVERAGE_UNGUARDED", "error", subject, "free tier can bill on overage and has neither a hard cap nor a working alert")
        checked = (s.get("evidence") or {}).get("checked_on", "")
        if checked:
            age = _age(checked, today)
            if age is None:
                add("E_EVIDENCE_DATE", "error", subject, "evidence checked_on is not an ISO date")
            elif age > max_age:
                add("W_STALE_EVIDENCE", "warn", subject, f"evidence is {age} days old (limit {max_age})")
    return findings


def evaluate_snapshot(inv: dict, snapshot: list[dict], *, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    max_snap = int(inv["policy"].get("max_snapshot_age_days", 7))
    by_provider = {s.get("provider"): s for s in inv["solutions"]}
    findings: list[Finding] = []

    def add(code, sev, subject, detail):
        findings.append(Finding(code, sev, subject, detail))

    for item in snapshot:
        provider = item.get("provider")
        rtype = item.get("resource_type", "?")
        rid = item.get("resource_id", "?")
        subject = f"{provider}/{rtype}/{rid}"
        sol = by_provider.get(provider)
        if sol is None:
            add("E_UNTRACKED_PROVIDER", "error", subject, "provider is not in the inventory; add it with evidence or remove the resource")
            continue
        if rtype not in sol.get("allowed_resource_types", []):
            add("E_UNEXPECTED_RESOURCE", "error", subject, f"resource type '{rtype}' is not expected for {sol['name']}; check whether it is billable")
        cost = item.get("monthly_cost_usd")
        if item.get("billable") is True or (isinstance(cost, (int, float)) and cost > 0):
            covered = sol.get("cost_status") == "approved-exception" and rtype in (sol.get("exception") or {}).get("covers", [])
            if covered:
                add("W_APPROVED_EXCEPTION_RESOURCE", "warn", subject, "billable, but covered by the owner's approved exception")
            else:
                add("E_BILLABLE_RESOURCE", "error", subject, f"billable resource (cost {cost})")
        elif item.get("billable") is None and cost is None:
            add("W_BILLING_UNKNOWN", "warn", subject, "billing status unknown; not proven free")
        age = _age(item.get("observed_on", ""), today)
        if age is None:
            add("W_SNAPSHOT_DATE", "warn", subject, "observed_on missing or not an ISO date")
        elif age > max_snap:
            add("W_STALE_SNAPSHOT", "warn", subject, f"observation is {age} days old (limit {max_snap})")
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--inventory", default=None)
    ap.add_argument("--snapshot", default=None, help="read-only export of a provider's resources")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = ap.parse_args(argv)
    try:
        inv = load_inventory(args.inventory)
        snap = load_snapshot(args.snapshot) if args.snapshot else []
    except ZeroCostConfigError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    findings = validate_inventory(inv) + evaluate_snapshot(inv, snap)
    errors = [f for f in findings if f.severity == "error"]
    warns = [f for f in findings if f.severity == "warn"]
    for f in findings:
        print(f"{f.severity.upper():5} {f.code:24} {f.subject}: {f.detail}")
    failed = bool(errors) or (args.strict and bool(warns))
    print(f"\n{'FAIL' if failed else 'PASS'}: {len(errors)} error(s), {len(warns)} warning(s), {len(inv['solutions'])} solution(s), {len(snap)} resource(s) checked")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
