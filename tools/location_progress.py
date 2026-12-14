"""TOOL-LOCPROG-001 - turn measured Location evidence into a progress figure and bar.

Read-only, standard library only. Input is the JSON written by tools/location_evidence.py.
The figure is EVIDENCE-BASED, NOT VERIFIED: each stage is worth 1.0 only when verified
(tests passing, service running); the evidence tool can award at most 0.5 for "tests
exist" and 0.5 for "service defined", so an unverified Location tops out at 67%.
A stage the evidence marks "not attributable" (None) is left out of that Location's sum.

    python tools/location_progress.py --evidence docs/architecture/LOCATION-EVIDENCE.json [--md OUT]
"""
from __future__ import annotations

import argparse
import json
import sys

STAGES = ("code_exists", "tests_exist", "deployed")
BAR_WIDTH = 20


def progress_pct(suggest):
    """Percent of the applicable stages achieved; None when no stage applies."""
    values = [suggest[s] for s in STAGES if suggest.get(s) is not None]
    if not values:
        return None
    return round(100.0 * sum(values) / len(values))


def bar(pct, width=BAR_WIDTH):
    if pct is None:
        return "[" + "?" * width + "]"
    filled = max(0, min(width, round(width * pct / 100.0)))
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def build_rows(entries):
    rows = []
    for e in entries:
        pct = progress_pct(e.get("suggest") or {})
        rows.append({"number": e.get("number"), "name": e.get("name"), "pid": e.get("pid"),
                     "pct": pct, "bar": bar(pct), "code_loc": e.get("code_loc"),
                     "own_tests": e.get("own_tests"), "kind": e.get("kind")})
    return rows


def render(rows):
    known = [r["pct"] for r in rows if r["pct"] is not None]
    mean = round(sum(known) / len(known)) if known else None
    out = ["| # | Location | PID | progress | bar | code LOC | own tests |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        shown = "n/a" if r["pct"] is None else "%d%%" % r["pct"]
        out.append("| %s | %s | %s | %s | `%s` | %s | %s |" % (
            r["number"], r["name"], r["pid"], shown, r["bar"], r["code_loc"], r["own_tests"]))
    out.append("")
    out.append("Platform mean over %d Locations with an applicable stage: %s%%. Unverified ceiling is 67%%." % (
        len(known), mean))
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--md")
    args = ap.parse_args(argv)
    try:
        with open(args.evidence, encoding="utf-8") as fh:
            entries = json.load(fh)
    except (OSError, ValueError) as exc:
        print("cannot read evidence: %s" % exc, file=sys.stderr)
        return 2
    if not isinstance(entries, list):
        print("evidence must be a list of Location records", file=sys.stderr)
        return 2
    text = render(build_rows(entries))
    if args.md:
        try:
            with open(args.md, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError as exc:
            print("cannot write %s: %s" % (args.md, exc), file=sys.stderr)
            return 2
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
