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

# Same name rules as tools/repo_extract.py so a pack that skipped the staging step is filtered the same way.
SECRET_NAME = re.compile(r"(^\.env|\.pem$|\.key$|\.p12$|id_rsa|id_ed25519|id_ecdsa|id_dsa|\.pfx$|\.kdbx$|credentials|secret.*\.json$)", re.I)
SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", "target", ".next",
             ".vercel", "vendor", ".turbo", ".ssh", ".gnupg"}
CATALOGUE_ROW = re.compile(r"^\|\s*\d+\s*\|\s*([^|]+?)\s*\|\s*(PID-[A-Z0-9]+)\s*\|")


def archive_stem(name):
    return name.replace(" ", "_").replace("/", "_")


def load_catalogue(path):
    """Return {pid: location name} from the catalogue table; names must not collide as folders or archives."""
    out, dirs, stems = {}, {}, {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = CATALOGUE_ROW.match(line)
            if m:
                name = re.sub(r"[\\/:*?\"<>|]", "-", m.group(1).strip("* `"))
                if not name.strip(".") or name != name.strip():
                    raise ValueError("unsafe Location name in catalogue: %r" % name)
                pid = m.group(2)
                if name.upper() == "UNASSIGNED":
                    raise ValueError("Location name %r is reserved for unmapped material" % name)
                for seen, key, what in ((dirs, name.lower(), "folder"), (stems, archive_stem(name).lower(), "archive name")):
                    if seen.setdefault(key, pid) != pid:
                        raise ValueError("Locations %s and %s would share one %s: %r" % (seen[key], pid, what, name))
                out[pid] = name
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


def within(path, root):
    """True when path resolves (following existing links) to root or below it."""
    real, base = os.path.realpath(path), os.path.realpath(root)
    return real == base or real.startswith(base + os.sep)


def copy_into(src, dst, rel, record, counters, out_root):
    """Copy one file via temp + replace; hash the bytes as written; refuse links that leave out_root."""
    name = os.path.basename(src)
    if SECRET_NAME.search(name):
        counters["secret_like_skipped"] += 1
        return
    if not is_regular(src):
        counters["not_regular_skipped"] += 1
        return
    if not within(os.path.dirname(dst), out_root):
        raise OSError("destination escapes the output root: " + dst)
    try:
        fh = open(src, "rb")
    except OSError:
        counters["unreadable"] += 1
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dst))
    h = hashlib.sha256()
    try:
        with os.fdopen(fd, "wb") as out, fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
                out.write(block)
        os.replace(tmp, dst)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    record.append({"path": rel, "bytes": os.path.getsize(dst), "sha256": h.hexdigest()})
    counters["copied"] += 1


def copy_tree(src_root, dst_root, rel_root, record, counters, out_root):
    def note_unlistable(_err):  # a directory that cannot be listed is counted, not silently skipped
        counters["unreadable"] += 1

    for base, dirs, files in os.walk(src_root, onerror=note_unlistable):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            src = os.path.join(base, f)
            sub = os.path.relpath(src, src_root)
            copy_into(src, os.path.join(dst_root, sub), os.path.join(rel_root, sub), record, counters, out_root)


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
                      "Documentation/01_Location_Profile/" + os.path.basename(prof), record, counters, out)
        if pid in docs:
            copy_tree(docs[pid], os.path.join(base, "Documentation", "02_Research_Packs"),
                      "Documentation/02_Research_Packs", record, counters, out)
        if pid in code:
            copy_tree(code[pid], os.path.join(base, "Application"), "Application", record, counters, out)
        if record:
            manifest = os.path.join(base, "FILING-MANIFEST.json")
            if not within(base, out):
                raise OSError("manifest location escapes the output root: " + base)
            write_json_atomic(manifest, {"pid": pid, "location": loc, "files": record})
            summary[loc] = {"pid": pid, "files": len(record), "bytes": sum(r["bytes"] for r in record)}
    return summary, unassigned, counters


def _write_archive(files, out, pack_dir, final):
    """Write files to a temp tar.gz in pack_dir; return (temp path, size). Caller replaces or removes it."""
    fd, tmp = tempfile.mkstemp(dir=pack_dir, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w:gz") as tf:
            for p in files:
                tf.add(p, arcname=os.path.relpath(p, out))
        return tmp, os.path.getsize(tmp)
    except (OSError, tarfile.TarError):
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _emit(files, out, pack_dir, stem, state, max_bytes, parts):
    """Archive files; while a finished archive is over max_bytes and holds more than one file, split it in half."""
    todo = [files]
    while todo:
        batch = todo.pop(0)
        tmp, size = _write_archive(batch, out, pack_dir, None)
        if size > max_bytes and len(batch) > 1:
            os.unlink(tmp)
            mid = len(batch) // 2
            todo[0:0] = [batch[:mid], batch[mid:]]
            continue
        state["n"] += 1
        final = os.path.join(pack_dir, "%s_part%02d.tar.gz" % (stem, state["n"]))
        try:
            os.replace(tmp, final)
        except OSError:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        parts.append({"location": stem, "part": os.path.basename(final), "bytes": size, "files": len(batch)})


def pack(out, pack_dir, max_bytes):
    """One tar.gz per part, measured after compression; a single file larger than max_bytes gets its own part."""
    os.makedirs(pack_dir, exist_ok=True)
    parts = []
    if not os.path.isdir(out):  # nothing was copied: zero parts, not an error
        return parts
    for loc in sorted(d for d in os.listdir(out) if os.path.isdir(os.path.join(out, d))):
        root = os.path.join(out, loc)
        files = sorted(os.path.join(b, f) for b, _, fs in os.walk(root) for f in fs)
        if files:
            stem = archive_stem(loc)
            _emit(files, out, pack_dir, stem, {"n": 0}, max_bytes, parts)
    return parts


def require_separate_and_empty(code_root, docs_root, profiles, out, pack_dir):
    """Inputs, tree and archives must be separate; the tree and archive dirs must start empty (no stale output)."""
    named = [("code root", code_root), ("docs root", docs_root), ("profiles", profiles), ("out", out), ("pack", pack_dir)]
    real = [(n, os.path.realpath(p)) for n, p in named if p]
    for i, (n1, a) in enumerate(real):
        for n2, b in real[i + 1:]:
            if a == b or a.startswith(b + os.sep) or b.startswith(a + os.sep):
                raise ValueError("%s and %s overlap: %s / %s" % (n1, n2, a, b))
    for n, p in (("out", out), ("pack", pack_dir)):
        if p and os.path.isdir(p) and os.listdir(p):
            raise ValueError("%s directory must be new or empty so no stale output is published: %s" % (n, p))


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
        require_separate_and_empty(a.code_root, a.docs_root, a.profiles, a.out, a.pack)
        summary, unassigned, counters = build(a.catalogue, a.profiles, a.code_root, a.docs_root, a.out)
        parts = pack(a.out, a.pack, int(a.max_mb * 1024 * 1024)) if a.pack else []
    except (OSError, ValueError, tarfile.TarError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(json.dumps({"locations": len(summary), "unassigned_pids": unassigned, "counters": counters,
                      "parts": len(parts), "oversize_parts": [p for p in parts if p["bytes"] > a.max_mb * 1024 * 1024],
                      "summary": summary}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
