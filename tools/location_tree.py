"""TOOL-TREE-001: assemble a populated per-Location filing tree and pack it in upload-sized parts.

Standard library only, no network, nothing deleted or edited in the sources (copies only).

    python tools/location_tree.py --catalogue docs/architecture/LOCATION-CATALOGUE.md \
        --profiles docs/locations --code-root STAGED_CODE --docs-root EXTRACTED_PACKS \
        --out TREE_DIR [--pack PACK_DIR --max-mb 6]

Layout written for each Location that has content (DEC-016/017/018: populated only, never an empty skeleton):
    <Location>/Application/<code base>/...            core code and functionality
    <Location>/Documentation/01_Location_Profile/     the generated profile
    <Location>/Documentation/02_Research_Packs/...    extracted packs of documents
    <Location>/Processing/Incoming  and  Archive      only if something is left to organise
    <Location>/FILING-MANIFEST.json                   every file with size and sha256
Code roots and doc roots hold one folder per PID (PID-XXX/<name>/...). Anything under a PID
that the catalogue does not know is listed as unassigned and copied to UNASSIGNED/, not guessed.
Files that look like secrets (.env*, key files) are skipped and counted, as in tools/repo_extract.py.
Exit 0 ok; 2 on an unreadable catalogue, missing root or write failure (no pack is written then).
"""
import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tarfile
import tempfile

SECRET_NAME = re.compile(r"(^\.env|\.pem$|\.key$|\.p12$|\.pfx$|^id_(rsa|ed25519|ecdsa)|\.kdbx$)", re.I)
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
CATALOGUE_ROW = re.compile(r"^\|\s*\d+\s*\|\s*([^|]+?)\s*\|\s*(PID-[A-Z0-9]+)\s*\|")


def load_catalogue(path):
    """Return {pid: location name} from the catalogue table."""
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = CATALOGUE_ROW.match(line)
            if m:
                name = re.sub(r"[\\/:*?\"<>|]", "-", m.group(1).strip("* `"))
                if not name.strip(".") or name != name.strip():
                    raise ValueError("unsafe Location name in catalogue: %r" % name)
                out[m.group(2)] = name
    if not out:
        raise ValueError("no Location rows found in catalogue")
    return out


def profile_for(pid, profiles_dir):
    """Find the generated profile that mentions the PID; None when absent."""
    if not os.path.isdir(profiles_dir):
        return None
    for name in sorted(os.listdir(profiles_dir)):
        p = os.path.join(profiles_dir, name)
        if name.endswith(".md") and os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as fh:
                if re.search(r"\b" + re.escape(pid) + r"\b", fh.read()):
                    return p
    return None


def is_regular(path):
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def copy_into(src, dst, rel, record, counters):
    """Copy one file via temp + replace so a link at dst is never written through."""
    name = os.path.basename(src)
    if SECRET_NAME.search(name):
        counters["secret_like_skipped"] += 1
        return
    if not is_regular(src):
        counters["not_regular_skipped"] += 1
        return
    try:
        digest = sha256_of(src)
    except OSError:
        counters["unreadable"] += 1
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dst))
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                out.write(block)
        os.replace(tmp, dst)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    record.append({"path": rel, "bytes": os.path.getsize(dst), "sha256": digest})
    counters["copied"] += 1


def copy_tree(src_root, dst_root, rel_root, record, counters):
    for base, dirs, files in os.walk(src_root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            src = os.path.join(base, f)
            sub = os.path.relpath(src, src_root)
            copy_into(src, os.path.join(dst_root, sub), os.path.join(rel_root, sub), record, counters)


def write_json_atomic(path, data):
    """Write via temp file and os.replace so a link at path is never written through."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def pid_dirs(root):
    if not root or not os.path.isdir(root):
        return {}
    return {d: os.path.join(root, d) for d in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, d))}


def build(catalogue, profiles, code_root, docs_root, out):
    names = load_catalogue(catalogue)
    code, docs = pid_dirs(code_root), pid_dirs(docs_root)
    counters = {"copied": 0, "secret_like_skipped": 0, "not_regular_skipped": 0, "unreadable": 0}
    summary, unassigned = {}, []
    for pid in sorted(set(names) | set(code) | set(docs)):
        loc = names.get(pid)
        if loc is None:
            unassigned.append(pid)
            loc = "UNASSIGNED/" + pid
        base = os.path.join(out, loc)
        record = []
        prof = profile_for(pid, profiles) if pid in names else None
        if prof:
            copy_into(prof, os.path.join(base, "Documentation", "01_Location_Profile", os.path.basename(prof)),
                      "Documentation/01_Location_Profile/" + os.path.basename(prof), record, counters)
        if pid in docs:
            copy_tree(docs[pid], os.path.join(base, "Documentation", "02_Research_Packs"),
                      "Documentation/02_Research_Packs", record, counters)
        if pid in code:
            copy_tree(code[pid], os.path.join(base, "Application"), "Application", record, counters)
        if record:
            manifest = os.path.join(base, "FILING-MANIFEST.json")
            write_json_atomic(manifest, {"pid": pid, "location": loc, "files": record})
            summary[loc] = {"pid": pid, "files": len(record), "bytes": sum(r["bytes"] for r in record)}
    return summary, unassigned, counters


def pack(out, pack_dir, max_bytes):
    """One tar.gz per part, each part under max_bytes when possible; a file larger than that gets its own part."""
    os.makedirs(pack_dir, exist_ok=True)
    parts = []
    for loc in sorted(d for d in os.listdir(out) if os.path.isdir(os.path.join(out, d))):
        root = os.path.join(out, loc)
        files = sorted(os.path.join(b, f) for b, _, fs in os.walk(root) for f in fs)
        batch, size, n = [], 0, 1

        def flush():
            nonlocal batch, size, n
            if not batch:
                return
            name = os.path.join(pack_dir, "%s_part%02d.tar.gz" % (loc.replace(" ", "_").replace("/", "_"), n))
            with tarfile.open(name, "w:gz") as tf:
                for p in batch:
                    tf.add(p, arcname=os.path.relpath(p, out))
            parts.append({"location": loc, "part": os.path.basename(name), "bytes": os.path.getsize(name)})
            batch, size, n = [], 0, n + 1

        for p in files:
            s = os.path.getsize(p)
            if batch and size + s > max_bytes * 2:  # gzip roughly halves text; recheck after write
                flush()
            batch.append(p)
            size += s
        flush()
    return parts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catalogue", required=True)
    ap.add_argument("--profiles", required=True)
    ap.add_argument("--code-root")
    ap.add_argument("--docs-root")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pack")
    ap.add_argument("--max-mb", type=float, default=6.0)
    a = ap.parse_args(argv)
    try:
        for r in (a.code_root, a.docs_root):
            if r and not os.path.isdir(r):
                raise OSError("missing root: " + r)
        summary, unassigned, counters = build(a.catalogue, a.profiles, a.code_root, a.docs_root, a.out)
        parts = pack(a.out, a.pack, int(a.max_mb * 1024 * 1024)) if a.pack else []
    except (OSError, ValueError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(json.dumps({"locations": len(summary), "unassigned_pids": unassigned, "counters": counters,
                      "parts": len(parts), "oversize_parts": [p for p in parts if p["bytes"] > a.max_mb * 1024 * 1024],
                      "summary": summary}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
