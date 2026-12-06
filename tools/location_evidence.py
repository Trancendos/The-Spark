"""TOOL-LOCEVID-001 - measure what each catalogue Location's code path contains in a platform checkout.

Read-only and standard library only. It reports MEASURED FACTS; it never marks a Location
"complete" and it does not run any code it reads.

    python tools/location_evidence.py --catalogue docs/architecture/LOCATION-CATALOGUE.md \
        --root /path/to/Tranc3 [--compose docker-compose.production.yml] [--other-compose docker-compose.planned-entities.yml] [--json OUT] [--md OUT]

What is measured per Location (each catalogue row lists one or more code paths):
  exists          the path is present in the checkout
  code_files/loc  source files and lines under the path
  dockerfile      a Dockerfile sits under the path
  compose         services in the production compose file(s) whose name equals the directory name
                  or whose build/context/dockerfile points at the path; compose_other is the same
                  for development/planned/optional files (a service being DEFINED is not evidence it is RUNNING)
  own_tests       test files under the path itself
  repo_tests      test files in the checkout's tests/ tree that mention the path or its module
                  name (by file name or by content). "Mentions" is a heuristic, not proof the
                  test exercises it, and a test that exists has not been shown to pass.

Proposed stage values (``suggest``) are rules, stated below, for the owner to change:
  Code exists   0 absent | 0.5 stub (fewer than STUB_LOC lines of code; a config-only path has none) | 1 otherwise
  Deployed      0 no production compose service | 0.5 service defined there (running is NOT verified).
                A service only in a development/planned/optional compose file earns nothing.
                None (not attributable) for a shared directory, or for code under src/, which runs
                inside the backend process rather than as its own service.
  Tests exist   0 none | 0.5 tests found (passing is NOT verified here)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field

STUB_LOC = 300  # lines; file count is not used, because small single-purpose services are the architecture
MAX_READ_BYTES = 2_000_000
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".cs", ".rb", ".php", ".c", ".cpp", ".h"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", "vendor", "target"}
TEST_NAME = re.compile(r"(^test_.*\.py$)|(_test\.(py|go)$)|(\.(test|spec)\.(ts|tsx|js|jsx)$)")
_ROW = re.compile(r"^\|\s*(\d+)\s*\|")


class EvidenceError(Exception):
    """The catalogue or checkout cannot be read as required."""


@dataclass
class Evidence:
    number: int
    name: str
    pid: str
    status: str
    paths: list[str]
    exists: bool = False
    files: int = 0
    code_files: int = 0
    code_loc: int = 0
    dockerfile: bool = False
    compose: list[str] = field(default_factory=list)  # services in the production-grade compose files
    compose_other: list[str] = field(default_factory=list)  # services in development/planned/optional compose files (no credit)
    own_tests: int = 0
    repo_tests: list[str] = field(default_factory=list)
    unreadable: int = 0
    kind: str = ""  # code | config-only | missing
    shared: bool = False  # path is a shared directory (deploy, web, ...): tests cannot be attributed to one Location
    suggest: dict[str, float | None] = field(default_factory=dict)  # None = cannot be measured from compose/tests here


def _read(path: str) -> str | None:
    """Text of a file, or None if it cannot be read. Callers count None as 'unreadable'."""
    try:
        with open(path, "rb") as fh:
            return fh.read(MAX_READ_BYTES).decode("utf-8", "replace")
    except OSError:
        return None


def parse_catalogue(text: str) -> list[Evidence]:
    rows: list[Evidence] = []
    for line in text.splitlines():
        if not _ROW.match(line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 8:
            raise EvidenceError(f"catalogue row has {len(cells)} cells, expected at least 8: {line[:60]}")
        paths = re.findall(r"`([^`]+)`", cells[7])
        rows.append(Evidence(int(cells[0]), cells[1].strip("*"), cells[2], cells[6], [p.rstrip("/") for p in paths]))
    if not rows:
        raise EvidenceError("no Location rows found in the catalogue")
    return rows


def _walk(base: str, errors: list):
    """Yield (path, name) for every file under base, skipping vendored/build directories.

    Directories the OS refuses to list are appended to ``errors`` so callers can report them
    instead of treating an unreadable directory as an empty one.
    """
    for root, dirs, files in os.walk(base, onerror=errors.append):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            yield os.path.join(root, name), name


def _name_variants(path: str) -> list[str]:
    """Spellings of a directory name a test file might use (``ice-box-service`` -> ``ice_box``)."""
    base = os.path.basename(path)
    stems = {base}
    for suffix in ("-service", "_service"):
        if base.endswith(suffix):
            stems.add(base[: -len(suffix)])
    return sorted({v for stem in stems for v in (stem, stem.replace("-", "_"), stem.replace("_", "-"))})


GENERIC = {"web", "deploy", "src", "docs", "api", "app", "tests", "workers"}


def _compose_services(compose_text: str) -> dict[str, str]:
    """service name -> its text block. Regex parse of the top-level ``services:`` section (no YAML dependency)."""
    start = re.search(r"^services:\s*$", compose_text, re.M)
    if not start:
        return {}
    body = compose_text[start.end():]
    end = re.search(r"^\S", body, re.M)  # next top-level key ends the section
    body = body[: end.start()] if end else body
    parts = re.split(r"^  ([A-Za-z0-9_.-]+):\s*$", body, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


_BUILD_LINE = re.compile(r"^\s+(?:build|context|dockerfile):\s*(\S.*)$", re.M)


def _builds_from(block: str, rel: str) -> bool:
    """True when a build/context/dockerfile line of this service block points into ``rel``."""
    wanted = (f"/{rel}", f"{rel}/", rel)
    return any(any(w in v for w in wanted) for v in _BUILD_LINE.findall(block))


def measure(row: Evidence, root: str, services: dict[str, str], other: dict[str, str], test_files: list[tuple[str, str]]) -> Evidence:
    for rel in row.paths:
        base = os.path.join(root, rel)
        if os.path.isfile(base):
            row.exists, row.files = True, row.files + 1
            continue
        if not os.path.isdir(base):
            continue
        row.exists = True
        walk_errors: list = []
        for path, name in _walk(base, walk_errors):
            row.files += 1
            if name.lower().startswith("dockerfile"):
                row.dockerfile = True
            if TEST_NAME.search(name):
                row.own_tests += 1
            if os.path.splitext(name)[1].lower() in CODE_EXT:
                text = _read(path)
                if text is None:
                    row.unreadable += 1
                    continue
                row.code_files += 1
                row.code_loc += text.count("\n")
        row.unreadable += len(walk_errors)
        leaf = os.path.basename(rel)
        for target, pool in ((row.compose, services), (row.compose_other, other)):
            for svc, block in pool.items():
                generic_leaf = leaf in GENERIC
                if ((svc == leaf and not generic_leaf) or _builds_from(block, rel)) and svc not in target:
                    target.append(svc)
        generic = leaf in GENERIC or rel in {"deploy", "web"} or rel.startswith("deploy/")
        if generic:
            row.shared = True
            continue  # shared directory: tests cannot be attributed to this Location by name
        dotted = rel.replace("/", ".").replace("-", "_")
        needles = [rel, dotted, f'"{leaf}"', f"'{leaf}'"]
        for tpath, ttext in test_files:
            name = os.path.basename(tpath).lower()
            by_name = any(len(v) >= 4 and v.lower().replace("-", "_") in name for v in _name_variants(rel))
            by_content = any(n in ttext for n in needles)
            if (by_name or by_content) and tpath not in row.repo_tests:
                row.repo_tests.append(tpath)
    row.repo_tests = sorted(row.repo_tests)
    row.kind = "missing" if not row.exists else ("config-only" if row.code_files == 0 else "code")
    code = 0.0 if not row.exists else (0.5 if row.code_loc < STUB_LOC else 1.0)
    in_backend = bool(row.paths) and all(p.startswith("src/") for p in row.paths)
    deployed_known = row.exists and not row.shared and not in_backend
    row.suggest = {
        "code_exists": code,
        "deployed": (0.5 if row.compose else 0.0) if (deployed_known or not row.exists) else None,
        "tests_exist": None if row.shared else (0.5 if (row.own_tests or row.repo_tests) else 0.0),
    }
    return row


def collect_tests(root: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    tests_dir = os.path.join(root, "tests")
    if not os.path.isdir(tests_dir):
        return found
    for path, name in _walk(tests_dir, []):
        if TEST_NAME.search(name):
            text = _read(path)
            found.append((os.path.relpath(path, root), text or ""))
    return found


def measure_all(catalogue_path: str, root: str, compose_files: list[str], other_files: list[str] | None = None) -> list[Evidence]:
    cat = _read(catalogue_path)
    if cat is None:
        raise EvidenceError(f"cannot read catalogue: {catalogue_path}")
    if not os.path.isdir(root):
        raise EvidenceError(f"checkout not found: {root}")
    def load(names: list[str]) -> dict[str, str]:
        merged: dict[str, str] = {}
        for name in names:
            text = _read(os.path.join(root, name))
            if text is None:
                raise EvidenceError(f"cannot read compose file: {name}")
            merged.update(_compose_services(text))
        return merged

    services, other = load(compose_files), load(other_files or [])
    tests = collect_tests(root)
    return [measure(r, root, services, other, tests) for r in parse_catalogue(cat)]


def to_markdown(rows: list[Evidence], root_label: str) -> str:
    out = [
        "<!-- GENERATED by tools/location_evidence.py - do not edit by hand -->",
        f"# Location evidence measured in {root_label} (TOOL-LOCEVID-001)",
        "",
        "Measured facts only. A service being *defined* in compose is not evidence it is running, and a test that",
        "*exists* has not been shown to pass. `repo tests` are test files that mention the path or its module name;",
        "that is a heuristic. See the tool docstring for the proposed stage rules.",
        "",
        "| # | Location | PID | path | kind | code files | code LOC | Dockerfile | production compose | other compose (dev/planned/optional) | own tests | repo tests |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        out.append(
            f"| {r.number} | {r.name} | {r.pid} | `{', '.join(r.paths)}` | {r.kind} | {r.code_files} | {r.code_loc} | "
            f"{'yes' if r.dockerfile else '-'} | {', '.join(r.compose) or '-'} | {', '.join(r.compose_other) or '-'} | {r.own_tests} | {'n/a (shared dir)' if r.shared else len(r.repo_tests)} |"
        )
    n = len(rows)
    out += [
        "",
        f"Totals: {sum(r.exists for r in rows)}/{n} paths exist; {sum(r.suggest['code_exists'] == 1.0 for r in rows)} are more than a stub; "
        f"{sum(bool(r.compose) for r in rows)} have a production compose service; {sum(bool(r.compose_other) and not r.compose for r in rows)} only a development/planned/optional one; {sum(bool(r.own_tests or r.repo_tests) for r in rows)} have at least one test file that mentions them.",
    ]
    return "\n".join(out) + "\n"


def _write(path: str, text: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError as exc:
        raise EvidenceError(f"cannot write {path}: {type(exc).__name__}") from exc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catalogue", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--compose", action="append", default=None)
    ap.add_argument("--other-compose", action="append", default=None, help="development / planned / optional compose files (recorded, not credited)")
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--label", help="how to name the checkout in the report, e.g. 'Tranc3 @ 5cb80a5'")
    args = ap.parse_args(argv)
    try:
        rows = measure_all(args.catalogue, args.root, args.compose or ["docker-compose.production.yml"], args.other_compose)
        if args.json:
            _write(args.json, json.dumps([asdict(r) for r in rows], indent=1, sort_keys=True) + "\n")
        if args.md:
            _write(args.md, to_markdown(rows, args.label or os.path.basename(args.root.rstrip("/"))))
    except EvidenceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{len(rows)} Locations; {sum(r.exists for r in rows)} paths exist; "
          f"{sum(bool(r.compose) for r in rows)} with a production compose service; "
          f"{sum(bool(r.own_tests or r.repo_tests) for r in rows)} with a mentioning test file")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
