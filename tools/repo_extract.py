"""TOOL-EXTRACT-001: stage a COPY of one repository's files, grouped by target Location.

Read-only on the source: it never edits, moves or deletes anything in --root. It copies regular files
into --out/<PID>/<label>/<relative path> and writes --out/MANIFEST-<label>.json (path, PID, bytes, sha256).
Never copied: symlinks, .git, dependency folders, committed build output, env (any .env*) and key files, files over
MAX_BYTES. The map is a JSON list of {"prefix", "pid", "why"}; first matching prefix wins; files with no
match go to PID "UNASSIGNED" so nothing is silently dropped.

    python3 tools/repo_extract.py --root R --label A --map map.json --out /scratch/staging

Exit 0 ok, 2 on an unreadable input, an unwritable output, or --out inside --root.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile

SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", "target", ".next",
             ".vercel", "vendor", ".turbo", ".ssh", ".gnupg"}
SECRET_NAME = re.compile(r"(^\.env|\.pem$|\.key$|\.p12$|id_rsa|id_ed25519|id_ecdsa|id_dsa|\.pfx$|credentials|secret.*\.json$)", re.I)
MAX_BYTES = 1_000_000
UNASSIGNED = "UNASSIGNED"
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def load_map(path):
    with open(path, encoding="utf-8") as fh:
        rules = json.load(fh)
    if not isinstance(rules, list):
        raise ValueError("map must be a JSON list")
    for r in rules:
        if not isinstance(r, dict) or not isinstance(r.get("prefix"), str) or not isinstance(r.get("pid"), str):
            raise ValueError("each map entry must be an object with string 'prefix' and 'pid'")
        if not SAFE_NAME.fullmatch(r["pid"]):
            raise ValueError("unsafe pid %r" % r["pid"])
    return rules


def assign(rel, rules):
    """Return the PID for a repo-relative POSIX path (first matching prefix wins)."""
    for r in rules:
        if rel == r["prefix"] or rel.startswith(r["prefix"].rstrip("/") + "/"):
            return r["pid"]
    return UNASSIGNED


def _open_source(path):
    return open(path, "rb")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_regular(path):
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def extract(root, label, rules, out):
    """Copy files into out; return (manifest rows, skipped reasons Counter-like dict)."""
    rows, skipped = [], {}
    for dirpath, dirs, names in os.walk(root, onerror=lambda e: (_ for _ in ()).throw(e)):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            src = os.path.join(dirpath, n)
            rel = os.path.relpath(src, root).replace(os.sep, "/")
            if os.path.islink(src):
                reason = "symlink"
            elif not _is_regular(src):
                reason = "not a regular file"
            elif SECRET_NAME.search(n):
                reason = "secret-like name"
            elif _size(src) > MAX_BYTES:
                reason = "over size limit"
            else:
                reason = None
            if reason:
                skipped[reason] = skipped.get(reason, 0) + 1
                continue
            pid = assign(rel, rules)
            dst = os.path.join(out, pid, label, rel)
            if os.path.commonpath([os.path.realpath(out), os.path.realpath(dst)]) != os.path.realpath(out):
                raise ValueError("destination escapes --out: %s" % rel)
            try:
                fsrc = _open_source(src)
            except OSError:
                skipped["unreadable"] = skipped.get("unreadable", 0) + 1
                continue
            with fsrc:
                os.makedirs(os.path.dirname(dst), exist_ok=True)  # destination errors propagate
                # write to a fresh temp file, then replace: never truncates an existing inode (hardlinks)
                fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dst), prefix=".stage-", suffix=".tmp")
                try:
                    with os.fdopen(fd, "wb") as fdst:
                        shutil.copyfileobj(fsrc, fdst)
                    os.replace(tmp, dst)
                except BaseException:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                    raise
            rows.append({"path": rel, "pid": pid, "bytes": os.path.getsize(dst), "sha256": sha256_of(dst)})
    return rows, skipped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--label", required=True, help="short neutral label for the repo (never its private name)")
    ap.add_argument("--map", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    if not SAFE_NAME.fullmatch(args.label):
        print("error: --label must be letters, digits, '-' or '_'", file=sys.stderr)
        return 2
    root, out = os.path.realpath(args.root), os.path.realpath(args.out)
    if out == root or out.startswith(root + os.sep):
        print("error: --out must be outside --root", file=sys.stderr)
        return 2
    try:
        rules = load_map(args.map)
        os.makedirs(out, exist_ok=True)
        rows, skipped = extract(root, args.label, rules, out)
        fd, tmp = tempfile.mkstemp(dir=out, prefix=".manifest-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"label": args.label, "files": rows, "skipped": skipped}, fh, indent=1)
            os.replace(tmp, os.path.join(out, "MANIFEST-%s.json" % args.label))
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except (OSError, ValueError, KeyError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("%s: %d files staged, skipped %s" % (args.label, len(rows), skipped or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
