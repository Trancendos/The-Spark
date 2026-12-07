"""TOOL-VERIFY-001 - re-check the claims in docs/architecture/REPO-SCAN-001.md against the checkouts.

Read-only, standard library only. Each claim is a declarative check in a JSON file, run by an
independent method (direct file listing, text search, ``git apply --check``) rather than by the
tool that produced the number. Output is PASS / FAIL / SKIP per claim; exit code 1 on any FAIL.

    python tools/verify_scan.py --claims config/scan-claims.json --base /home/user/trancendos [--spark .]

Check types (``type``):
  path_exists      path present                      {path}
  file_count       files directly in a directory     {path, equals|at_least, suffix?}
  tree_count       files under a directory, any depth {path, equals|at_least}
  empty_repo       directory holds nothing but .git  {path}
  absent_names     no file with these names anywhere under path  {path, names[]}
  text_absent      file lacks every regex            {path, patterns[]}
  text_present     file contains the regex           {path, pattern}
  patch_applies    ``git apply --check`` passes      {patch, repo}
  json_count       count of objects with a field     {path, field, equals_value, equals|at_least}
SKIP means the needed checkout is missing, never a silent pass.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass

SKIP_DIRS = {".git", "node_modules", "__pycache__"}
_READ_LIMIT = 4_000_000


class VerifyError(Exception):
    """The claims file or arguments cannot be used."""


@dataclass
class Result:
    id: str
    status: str  # PASS | FAIL | SKIP
    detail: str


def _read(path: str) -> str | None:
    try:
        with open(path, "rb") as fh:
            data = fh.read(_READ_LIMIT + 1)
        if len(data) > _READ_LIMIT:
            return None  # truncated: absence in a prefix proves nothing, so callers must SKIP, never PASS
        return data.decode("utf-8", "replace")
    except OSError:
        return None


def _exists(path: str) -> bool:
    """True if the path exists; an unreadable path is reported as absent (the claim then SKIPs, never passes)."""
    try:
        return os.path.exists(path)
    except OSError:
        return False


def _resolve(claim: dict, key: str, base: str, spark: str) -> str:
    raw = claim[key]
    return os.path.join(spark, raw[len("spark:"):]) if raw.startswith("spark:") else os.path.join(base, raw)


def _count_cmp(claim: dict, n: int) -> tuple[bool, str]:
    if "equals" in claim:
        return n == claim["equals"], f"found {n}, expected {claim['equals']}"
    if "at_least" in claim:
        return n >= claim["at_least"], f"found {n}, expected at least {claim['at_least']}"
    raise VerifyError(f"claim {claim.get('id')} needs equals or at_least")


def _walk_files(root: str, errors: list[str]):
    for dirpath, dirs, names in os.walk(root, onerror=lambda exc: errors.append(type(exc).__name__)):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            yield os.path.join(dirpath, n)


def run_claim(claim: dict, base: str, spark: str) -> Result:
    cid, kind = claim["id"], claim["type"]
    if kind == "patch_applies":
        patch, repo = (os.path.abspath(_resolve(claim, k, base, spark)) for k in ("patch", "repo"))
        if not os.path.isfile(patch) or not os.path.isdir(repo):
            return Result(cid, "SKIP", "patch or repo missing")
        try:
            proc = subprocess.run(["git", "-C", repo, "apply", "--check", patch], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return Result(cid, "SKIP", f"git unavailable: {type(exc).__name__}")
        return Result(cid, "PASS" if proc.returncode == 0 else "FAIL", "applies cleanly" if proc.returncode == 0 else proc.stderr.strip()[:120])
    path = _resolve(claim, "path", base, spark)
    if not _exists(path):
        return Result(cid, "SKIP", f"not checked out: {claim['path']}")
    if kind == "path_exists":
        return Result(cid, "PASS", "present")
    if kind == "file_count":
        suffix = claim.get("suffix", "")
        try:
            n = sum(1 for e in os.listdir(path) if e.endswith(suffix) and os.path.isfile(os.path.join(path, e)))
        except OSError as exc:
            return Result(cid, "SKIP", f"cannot list: {type(exc).__name__}")
        ok, detail = _count_cmp(claim, n)
        return Result(cid, "PASS" if ok else "FAIL", detail)
    if kind == "tree_count":
        _count_cmp(claim, 0)  # a claim with no comparator is a claims-file error, whatever the tree holds
        errors: list[str] = []
        n = sum(1 for _ in _walk_files(path, errors))
        if errors:
            return Result(cid, "SKIP", f"incomplete scan: {errors[0]}")
        ok, detail = _count_cmp(claim, n)
        return Result(cid, "PASS" if ok else "FAIL", detail)
    if kind == "empty_repo":
        try:
            extra = [e for e in os.listdir(path) if e != ".git"]
        except OSError as exc:
            return Result(cid, "SKIP", f"cannot list: {type(exc).__name__}")
        return Result(cid, "PASS" if not extra else "FAIL", "only .git" if not extra else f"has {extra[:3]}")
    if kind == "absent_names":
        names = set(claim["names"])
        errors = []
        hits = [p for p in _walk_files(path, errors) if os.path.basename(p) in names or p.endswith((".pem", ".key"))]
        if errors:
            return Result(cid, "SKIP", f"incomplete scan: {errors[0]}")
        return Result(cid, "PASS" if not hits else "FAIL", "none found" if not hits else f"{len(hits)} found, first: {os.path.relpath(hits[0], path)}")
    if kind in ("text_absent", "text_present"):
        text = _read(path)
        if text is None:
            return Result(cid, "SKIP", "cannot read file")
        if kind == "text_present":
            found = re.search(claim["pattern"], text, re.M) is not None
            return Result(cid, "PASS" if found else "FAIL", "pattern present" if found else "pattern not found")
        hits = [p for p in claim["patterns"] if re.search(p, text, re.M)]
        return Result(cid, "PASS" if not hits else "FAIL", "none of the patterns present" if not hits else f"present: {hits}")
    if kind == "json_count":
        text = _read(path)
        try:
            data = json.loads(text or "")
        except ValueError:
            return Result(cid, "SKIP", "not valid JSON")
        n = sum(1 for row in data if isinstance(row, dict) and row.get(claim["field"]) == claim["equals_value"])
        ok, detail = _count_cmp(claim, n)
        return Result(cid, "PASS" if ok else "FAIL", detail)
    raise VerifyError(f"unknown check type: {kind}")


def load_claims(path: str) -> list[dict]:
    text = _read(path)
    if text is None:
        raise VerifyError(f"cannot read claims: {path}")
    try:
        claims = json.loads(text)["claims"]
    except (ValueError, KeyError, TypeError):
        raise VerifyError("claims file is not valid") from None
    ids = [c.get("id") for c in claims if isinstance(c, dict)]
    if len(ids) != len(claims) or len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        raise VerifyError("every claim needs a unique string id")
    return claims


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--claims", required=True)
    ap.add_argument("--base", required=True, help="directory holding the checkouts")
    ap.add_argument("--spark", default=".", help="this repository's root (for 'spark:' paths)")
    args = ap.parse_args(argv)
    try:
        results = [run_claim(c, args.base, args.spark) for c in load_claims(args.claims)]
    except (VerifyError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for r in results:
        print(f"{r.status:5} {r.id:34} {r.detail}")
    fails = sum(r.status == "FAIL" for r in results)
    print(f"{sum(r.status == 'PASS' for r in results)} pass, {fails} fail, {sum(r.status == 'SKIP' for r in results)} skip")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
