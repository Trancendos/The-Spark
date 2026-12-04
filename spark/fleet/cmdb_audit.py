"""FN-FLEET-CMDB-001 - read-only integrity audit of the Tranc3 EA workbook CSVs.

Generalises the workbook's own governance checks (every canonical service key
must appear in the security / deployment sheets) into a standalone audit that
runs without Excel. Column names match docs/architecture/ea-workbook/
02_service_inventory.csv and 06_service_deployments.csv as of Tranc3 5cb80a5.
Never writes.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

BLANK_OWNER = {"", "unknown", "tbd", "n/a"}
PLACEHOLDER_OWNER = "unmapped"


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # error | warn
    key: str
    detail: str


def _rows(path: str | Path) -> list[dict]:
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ValueError(f"cannot read workbook sheet {Path(path).name}: {type(exc).__name__}") from exc


def audit_workbook(inventory_csv: str | Path, deployments_csv: str | Path) -> list[Issue]:
    inv, dep = _rows(inventory_csv), _rows(deployments_csv)
    issues: list[Issue] = []

    counts = Counter(r["ServiceID"] for r in inv)
    for sid, n in counts.items():
        if n > 1:
            issues.append(Issue("CMDB-001", "error", sid, f"ServiceID appears {n} times in inventory"))

    inv_by_id = {r["ServiceID"]: r for r in inv}
    dep_by_id = {r["DeploymentID"]: r for r in dep}
    deps_for = defaultdict(list)
    for d in dep:
        deps_for[d["ServiceID"]].append(d)

    for sid, row in inv_by_id.items():
        if sid not in deps_for:
            issues.append(Issue("CMDB-002", "error", sid, "no deployment row references this canonical service key"))
        owner = row["Owner"].strip().lower()
        if owner in BLANK_OWNER:
            issues.append(Issue("CMDB-005", "error", sid, f"inventory owner is {row['Owner']!r}"))
        elif owner == PLACEHOLDER_OWNER:
            # The workbook's own tracked placeholder for "assignment pending": visible, not a defect.
            issues.append(Issue("CMDB-008", "warn", sid, "owner is the 'Unmapped' placeholder; assign a named owner"))
        link = row.get("DeploymentID", "").strip()
        if link:
            target = dep_by_id.get(link)
            if target is None:
                issues.append(Issue("CMDB-006", "error", sid, f"inventory DeploymentID {link} not found in deployments"))
            elif target["ServiceID"] != sid:
                issues.append(Issue("CMDB-007", "error", sid, f"{link} belongs to {target['ServiceID']}, not {sid}"))

    for d in dep:
        sid = d["ServiceID"]
        if sid not in inv_by_id:
            issues.append(Issue("CMDB-003", "error", sid, f"deployment {d['DeploymentID']} references a service missing from inventory"))
            continue
        a, b = inv_by_id[sid]["Owner"].strip(), d["Owner"].strip()
        if a and b and a != b:
            issues.append(Issue("CMDB-004", "warn", sid, f"owner differs: inventory={a!r} deployment {d['DeploymentID']}={b!r}"))
    return sorted(issues, key=lambda i: (i.severity != "error", i.code, i.key))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("workbook_dir", help="directory holding 02_service_inventory.csv and 06_service_deployments.csv")
    args = ap.parse_args(argv)
    base = Path(args.workbook_dir)
    try:
        issues = audit_workbook(base / "02_service_inventory.csv", base / "06_service_deployments.csv")
    except ValueError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    for i in issues:
        print(f"{i.severity.upper():5} {i.code} {i.key}: {i.detail}")
    errors = sum(i.severity == "error" for i in issues)
    print(f"\n{len(issues)} issue(s), {errors} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
