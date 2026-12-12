"""FN-FLEET-LEDGER-001 - zero-cost / licence validation tracker.

Turns the user's rules into executable checks: every dependency must be free,
carry an acceptable licence, have a free backup, and be backed by evidence.
Run ``python -m spark.fleet.ledger`` (exit 1 on any error) or ``--markdown`` to
regenerate docs/fleet/VALIDATION-TRACKER.md.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import asdict, dataclass
from datetime import date

from spark.fleet.registry import STATES, Fleet, FleetConfigError, FleetServer, load_fleet

# Licences accepted without a note. MPL-2.0 is file-level copyleft: fine to use
# unmodified. "LicenseRef-Trancendos-Internal" marks first-party code.
PERMISSIVE = {
    "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0",
    "PSF-2.0", "Unlicense", "CC0-1.0", "LicenseRef-Trancendos-Internal",
}
# Accepted, but running a modified copy as a network service carries obligations.
COPYLEFT = {"GPL-3.0-or-later", "GPL-3.0-only", "AGPL-3.0-only", "AGPL-3.0-or-later", "LGPL-3.0-or-later"}


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str  # error | warn
    subject: str
    detail: str


@dataclass
class LedgerReport:
    findings: list
    role_coverage: dict

    @property
    def errors(self) -> list:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "errors": len(self.errors),
            "warnings": len(self.findings) - len(self.errors),
            "findings": [asdict(f) for f in self.findings],
            "role_coverage": self.role_coverage,
        }


def policy_violations(server: FleetServer) -> list[str]:
    """Why this server could not be adopted under the zero-cost / open-licence rule."""
    out = []
    if server.cost_usd_monthly is None:
        out.append("cost-unknown")
    elif server.cost_usd_monthly > 0:
        out.append("non-zero-cost")
    if server.source_kind in ("hosted_paid", "proprietary", "source_available"):
        out.append(f"source-kind:{server.source_kind}")
    if server.license not in PERMISSIVE and server.license not in COPYLEFT:
        out.append(f"licence-not-accepted:{server.license}")
    return out


def promotion_blockers(server: FleetServer, target: str) -> list[str]:
    """What must be fixed before ``server`` may move to state ``target``."""
    if target not in STATES:
        return [f"unknown-state:{target}"]
    if STATES.index(target) <= STATES.index("planned"):
        return []
    blockers = policy_violations(server)
    if server.evidence.grade != "primary":
        blockers.append("licence-evidence-not-primary")
    return blockers


def validate(fleet: Fleet, *, today: date | None = None) -> LedgerReport:
    today = today or date.today()
    max_age = int(fleet.policy.get("max_evidence_age_days", 90))
    findings: list[Finding] = []

    def add(code, severity, subject, detail):
        findings.append(Finding(code, severity, subject, detail))

    for s in fleet.servers.values():
        violations = policy_violations(s)
        advanced = s.state_index >= STATES.index("configured")
        for v in violations:
            if advanced:
                add("E_POLICY", "error", s.id, f"{s.name} is {s.state} but fails policy: {v}")
            else:
                add("W_BLOCKED_BY_POLICY", "warn", s.id, f"{s.name} cannot be promoted: {v}")
        if s.license in COPYLEFT:
            add("W_COPYLEFT", "warn", s.id, f"{s.name} is {s.license}: unmodified self-hosting is fine; review before modifying or redistributing")
        if s.state_index >= STATES.index("connected") and s.evidence.grade != "primary":
            add("E_EVIDENCE", "error", s.id, f"{s.name} is {s.state} without primary licence evidence")
        elif s.evidence.grade != "primary":
            add("W_EVIDENCE", "warn", s.id, f"{s.name} licence evidence is {s.evidence.grade}; read the LICENSE file before promotion")
        if s.evidence.checked_on:
            try:
                age = (today - date.fromisoformat(s.evidence.checked_on)).days
            except ValueError:
                add("E_EVIDENCE_DATE", "error", s.id, f"evidence date {s.evidence.checked_on!r} is not an ISO date (YYYY-MM-DD)")
            else:
                if age > max_age:
                    add("W_STALE_EVIDENCE", "warn", s.id, f"licence evidence is {age} days old (limit {max_age})")
        if s.write_enabled and s.state != "verified":
            add("E_WRITE_UNVERIFIED", "error", s.id, "write_enabled requires state 'verified'")
        for fb in s.fallbacks:
            other = fleet.servers.get(fb)
            if other is None:
                add("E_UNKNOWN_FALLBACK", "error", s.id, f"fallback {fb} is not in the registry")
            elif policy_violations(other):
                add("E_FALLBACK_NOT_FREE", "error", s.id, f"fallback {fb} fails policy: {', '.join(policy_violations(other))}")
        for mode in ("offline", "local_online", "web"):
            if mode not in s.modes:
                add("W_MODE_UNDECLARED", "warn", s.id, f"mode '{mode}' not declared")

    coverage = {}
    for role, spec in fleet.roles.items():
        members = fleet.by_role(role)
        compliant = [m for m in members if not policy_violations(m)]
        live = [m for m in compliant if m.state_index >= STATES.index("configured")]
        need = int(spec.get("min_compliant", 1))
        coverage[role] = {
            "compliant": [m.id for m in compliant],
            "live": [m.id for m in live],
            "required": need,
            "blocked": [m.id for m in members if policy_violations(m)],
        }
        if len(compliant) < need:
            add("E_ROLE_REDUNDANCY", "error", role, f"{len(compliant)} compliant server(s), need {need}")
        if spec.get("needs_live_floor") and not live:
            add("E_NO_LIVE_FLOOR", "error", role, "no compliant server is configured yet")
    for s in fleet.servers.values():
        if s.role not in fleet.roles:
            add("E_UNKNOWN_ROLE", "error", s.id, f"role {s.role!r} is not declared")
    return LedgerReport(findings, coverage)


def to_markdown(fleet: Fleet, report: LedgerReport) -> str:
    lines = [
        "# MCP Fleet - Validation Tracker (generated)",
        "",
        "Generated by `python -m spark.fleet.ledger --markdown`; edit `config/mcp-fleet.json`, not this file.",
        "",
        f"Result: **{'PASS' if report.ok else 'FAIL'}** - {len(report.errors)} error(s), {len(report.findings) - len(report.errors)} warning(s).",
        "",
        "| ID | Name | Role | State | Licence | Cost/mo | Evidence | Policy |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in fleet.servers.values():
        cost = "unknown" if s.cost_usd_monthly is None else f"${s.cost_usd_monthly:g}"
        v = policy_violations(s)
        lines.append(
            f"| {s.id} | {s.name} | {s.role} | {s.state} | {s.license} | {cost} | {s.evidence.grade} | {'OK' if not v else 'BLOCKED: ' + ', '.join(v)} |"
        )
    lines += ["", "## Role coverage", "", "| Role | Compliant | Live | Required | Blocked |", "|---|---|---|---|---|"]
    for role, c in report.role_coverage.items():
        lines.append(f"| {role} | {', '.join(c['compliant']) or '-'} | {', '.join(c['live']) or '-'} | {c['required']} | {', '.join(c['blocked']) or '-'} |")
    lines += ["", "## Findings", ""]
    lines += [f"- **{f.severity.upper()}** `{f.code}` {f.subject}: {f.detail}" for f in report.findings] or ["- none"]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--markdown", action="store_true")
    args = ap.parse_args(argv)
    try:
        fleet = load_fleet(args.config)
    except (FleetConfigError, ValueError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    report = validate(fleet)
    if args.markdown:
        sys.stdout.write(to_markdown(fleet, report))
    else:
        for f in report.findings:
            print(f"{f.severity.upper():5} {f.code:22} {f.subject}: {f.detail}")
        print(f"\n{'PASS' if report.ok else 'FAIL'}: {len(report.errors)} error(s)")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
