"""TOOL-PLACE-001 - propose which Location each file in a mixed repository belongs to.

Read-only and standard library only. It never moves, edits or deletes anything.

    python tools/placement_map.py --root /path/to/repo --rules config/placement-rules.json \
        --catalogue docs/architecture/LOCATION-CATALOGUE.md [--recursive] [--json OUT] [--md OUT]

Matching is by FILE NAME against ordered rules (first match wins). That is a heuristic: it
says where a name suggests a file belongs, not what the code does. Files no rule matches are
listed as unmapped. A test file (``x.test.ts``) is matched on its subject (``x``), so tests
travel with the code they test. Rule PIDs are checked against the catalogue so a typo cannot
silently send files to a Location that does not exist.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass

SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv"}
CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".py", ".go", ".rs", ".java", ".kt", ".cs", ".rb", ".php"}
MAX_READ_BYTES = 2_000_000
_PID = re.compile(r"^\|\s*\d+\s*\|[^|]*\|\s*(PID-[A-Z0-9]{3})\s*\|", re.M)
_TEST_SUFFIX = re.compile(r"\.(test|spec)$", re.I)


class PlacementError(Exception):
    """Rules, catalogue or checkout cannot be used as given."""


@dataclass(frozen=True)
class Rule:
    id: str
    pid: str
    pattern: re.Pattern[str]
    why: str


@dataclass
class Placement:
    path: str
    pid: str | None
    rule: str | None
    why: str
    lines: int
    is_test: bool


def _read(path: str) -> str | None:
    try:
        with open(path, "rb") as fh:
            return fh.read(MAX_READ_BYTES).decode("utf-8", "replace")
    except OSError:
        return None


def load_rules(rules_path: str, known_pids: set[str]) -> list[Rule]:
    text = _read(rules_path)
    if text is None:
        raise PlacementError(f"cannot read rules: {rules_path}")
    try:
        data = json.loads(text)
        raw = data["rules"]
    except (ValueError, KeyError, TypeError) as exc:
        raise PlacementError(f"rules file is not valid: {type(exc).__name__}") from None
    if not isinstance(raw, list) or not raw:
        raise PlacementError("rules file has no rules")
    rules: list[Rule] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict) or not all(isinstance(entry.get(k), str) and entry.get(k) for k in ("id", "pid", "pattern", "why")):
            raise PlacementError(f"rule needs non-empty string id, pid, pattern and why: {str(entry)[:60]}")
        if entry["id"] in seen:
            raise PlacementError(f"duplicate rule id: {entry['id']}")
        seen.add(entry["id"])
        if entry["pid"] not in known_pids:
            raise PlacementError(f"rule {entry['id']} names {entry['pid']}, which is not a Location in the catalogue")
        try:
            pattern = re.compile(entry["pattern"], re.IGNORECASE)
        except re.error as exc:
            raise PlacementError(f"rule {entry['id']} has an invalid pattern: {exc}") from None
        rules.append(Rule(entry["id"], entry["pid"], pattern, entry["why"]))
    return rules


def catalogue_pids(catalogue_path: str) -> set[str]:
    text = _read(catalogue_path)
    if text is None:
        raise PlacementError(f"cannot read catalogue: {catalogue_path}")
    pids = set(_PID.findall(text))
    if not pids:
        raise PlacementError("no Locations found in the catalogue")
    return pids


def match(stem: str, rules: list[Rule]) -> Rule | None:
    subject = _TEST_SUFFIX.sub("", stem)
    return next((r for r in rules if r.pattern.search(subject)), None)


def _files(root: str, recursive: bool, errors: list):
    if not recursive:
        try:
            names = sorted(os.listdir(root))
        except OSError as exc:
            errors.append(exc)
            return
        for name in names:
            path = os.path.join(root, name)
            if os.path.isfile(path):
                yield path
        return
    for dirpath, dirs, names in os.walk(root, onerror=errors.append):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            yield os.path.join(dirpath, name)


def place(root: str, rules: list[Rule], recursive: bool = False) -> tuple[list[Placement], int]:
    """Placements for every source file under ``root``, and a count of directories that could not be listed."""
    if not os.path.isdir(root):
        raise PlacementError(f"checkout not found: {root}")
    errors: list = []
    out: list[Placement] = []
    for path in _files(root, recursive, errors):
        name = os.path.basename(path)
        stem, ext = os.path.splitext(name)
        if ext.lower() not in CODE_EXT:
            continue
        text = _read(path)
        rule = match(stem, rules)
        out.append(Placement(
            os.path.relpath(path, root), rule.pid if rule else None, rule.id if rule else None,
            rule.why if rule else "no rule matches this name", (text or "").count("\n"), bool(_TEST_SUFFIX.search(stem)),
        ))
    return out, len(errors)


def to_markdown(items: list[Placement], label: str, unlistable: int) -> str:
    by_pid: dict[str, list[Placement]] = defaultdict(list)
    for it in items:
        by_pid[it.pid or "UNMAPPED"].append(it)
    out = [
        "<!-- GENERATED by tools/placement_map.py - do not edit by hand -->",
        f"# Proposed placement of files in {label} (TOOL-PLACE-001)",
        "",
        "PROPOSED. Matching is by file name only, so a mapping is a starting point for the owner's review, not a",
        "statement of what the code does. Nothing has been moved. Rules: `config/placement-rules.json`.",
        "",
        f"{len(items)} source files; {sum(1 for i in items if i.pid)} matched; {len(by_pid.get('UNMAPPED', []))} unmapped; "
        f"{sum(i.lines for i in items):,} lines. Directories that could not be listed: {unlistable}.",
        "",
        "| Location (PID) | files | lines | rules used | files |",
        "|---|---|---|---|---|",
    ]
    for pid in sorted(by_pid, key=lambda p: (p == "UNMAPPED", -len(by_pid[p]), p)):
        group = by_pid[pid]
        rules_used = ", ".join(sorted({g.rule for g in group if g.rule})) or "-"
        files = ", ".join(f"`{g.path}`" for g in sorted(group, key=lambda g: g.path))
        out.append(f"| {pid} | {len(group)} | {sum(g.lines for g in group):,} | {rules_used} | {files} |")
    return "\n".join(out) + "\n"


def _write(path: str, text: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError as exc:
        raise PlacementError(f"cannot write {path}: {type(exc).__name__}") from exc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--rules", required=True)
    ap.add_argument("--catalogue", required=True)
    ap.add_argument("--recursive", action="store_true")
    ap.add_argument("--label")
    ap.add_argument("--json")
    ap.add_argument("--md")
    args = ap.parse_args(argv)
    try:
        rules = load_rules(args.rules, catalogue_pids(args.catalogue))
        items, unlistable = place(args.root, rules, args.recursive)
        label = args.label or os.path.basename(args.root.rstrip("/"))
        if args.json:
            _write(args.json, json.dumps([asdict(i) for i in items], indent=1, sort_keys=True) + "\n")
        if args.md:
            _write(args.md, to_markdown(items, label, unlistable))
    except PlacementError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{len(items)} source files; {sum(1 for i in items if i.pid)} matched; {sum(1 for i in items if not i.pid)} unmapped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
