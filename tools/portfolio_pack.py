"""TOOL-PACK-001: turn resolver proposals into Portfolio Documentation Packs plus a Knowledge Base cross-link index.

Standard library only; no network. Reads the report written by tools/entity_resolve.py and writes, per
classified entity, a pack folder (PACK.json manifest + pack.md) and a KB index (kb/INDEX.json, kb/INDEX.md)
that links each pack to its parent, children and ancestors. Never overwrites: if a pack file exists and the
new text differs, the new text is written beside it as pack.DRAFT-<hash>.md for a human to merge.

    python tools/portfolio_pack.py --report REPORT.json --out OUT_DIR [--content DIR] [--frameworks FILE]

--content DIR holds optional section text as DIR/<entity-id>/<SECTION-ID>.md. Unclassified items are listed, not packed.
Exit 0 ok; 2 unreadable or malformed input, or an unsafe id (nothing further is written).
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile

PACK_VERSION = "0.1.0"
PLACEHOLDER = "TO CONFIRM"
SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def slug(value):
    """Filesystem-safe name. Ids that needed cleaning get a short hash so 'x/y' and 'x_y' never share a folder."""
    raw = str(value)
    s = SAFE.sub("_", raw).strip(".")
    if not s:
        raise ValueError("unsafe entity id: %r" % (value,))
    return s if s == raw else "%s-%s" % (s, hashlib.sha256(raw.encode()).hexdigest()[:8])


def write_new(path, text, out_root, counters):
    """Create path; if it exists with different text, write a DRAFT beside it; identical text is a no-op."""
    real, base = os.path.realpath(os.path.dirname(path)), os.path.realpath(out_root)
    if not (real == base or real.startswith(base + os.sep)):
        raise OSError("path escapes the output root: " + path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            same = fh.read() == text
        if same:
            counters["unchanged"] += 1
            return path
        root, ext = os.path.splitext(path)
        digest = hashlib.sha256(text.encode()).hexdigest()[:8]
        n = 0
        while True:  # never replace a draft a human may have edited: identical -> reuse, different -> next name
            path = "%s.DRAFT-%s%s%s" % (root, digest, "" if n == 0 else "-%d" % n, ext)
            if not os.path.exists(path):
                counters["drafts"] += 1
                break
            with open(path, encoding="utf-8") as fh:
                if fh.read() == text:
                    counters["unchanged"] += 1
                    return path
            n += 1
    else:
        counters["created"] += 1
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return path


def section_text(entity, sec, content_dir):
    if content_dir:
        p = os.path.join(content_dir, slug(entity["id"]), slug(sec["id"]) + ".md")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                return fh.read().strip()
    return None


def render_pack(entity, kind_def, content_dir):
    res = entity.get("sections", {})
    lines = ["# %s (%s)" % (entity.get("name") or entity["id"], entity["kind"]),
             "", "Pack PACK-%s-%s - v%s - DRAFT. Generated from discovery record `%s`; %s marks what no source supplies."
             % (entity["kind"].upper(), slug(entity["id"]), PACK_VERSION, entity["id"], PLACEHOLDER), ""]
    for sec in kind_def["sections"]:
        lines.append("## %s %s" % (sec["id"], sec["title"]))
        if sec["id"] in res.get("filled", []):
            lines.append(section_text(entity, sec, content_dir) or "Recorded as filled; text not supplied to this run.")
        elif sec["id"] in res.get("inherited", {}):
            lines.append("Inherited from %s." % res["inherited"][sec["id"]])
        else:
            lines.append(PLACEHOLDER)
        lines.append("")
    return "\n".join(lines)


def build(report, frameworks, out, content_dir):
    counters = {"created": 0, "drafts": 0, "unchanged": 0}
    ents = [e for e in report["proposals"] if e.get("status") == "proposed"]
    skipped = [e["id"] for e in report["proposals"] if e.get("status") != "proposed"]
    by_id = {e["id"]: e for e in report["proposals"]}
    kids = {}
    for e in ents:
        kids.setdefault(e.get("parent"), []).append(e["id"])
    index = []
    for e in ents:
        kd = frameworks["kinds"][e["kind"]]
        base = os.path.join(out, "packs", e["kind"], slug(e["id"]))
        text = render_pack(e, kd, content_dir)
        res = e.get("sections", {"filled": [], "inherited": {}, "missing": []})
        total = len(kd["sections"])
        done = len(res["filled"]) + len(res["inherited"])
        manifest = {"pack_id": "PACK-%s-%s" % (e["kind"].upper(), slug(e["id"])), "version": PACK_VERSION,
                    "revision": hashlib.sha256(text.encode()).hexdigest()[:12], "entity_id": e["id"], "kind": e["kind"],
                    "name": e.get("name"), "parent": e.get("parent"), "sections": res, "issues": e.get("issues", [])}
        written = write_new(os.path.join(base, "pack.md"), text, out, counters)
        write_new(os.path.join(base, "PACK.json"), json.dumps(manifest, indent=1), out, counters)
        index.append({"entity_id": e["id"], "name": e.get("name"), "kind": e["kind"],
                      "pack": os.path.relpath(written, out).replace(os.sep, "/"),
                      "parent": e.get("parent") if e.get("parent") in by_id else None, "children": sorted(kids.get(e["id"], [])),
                      "completeness": round(done / total, 2) if total else 1.0, "missing": res["missing"], "issues": e.get("issues", [])})
    md = ["# Knowledge Base: portfolio pack index", "", "| Entity | Kind | Complete | Parent | Children | Pack |", "|---|---|---|---|---|---|"]
    for i in index:
        md.append("| %s | %s | %d%% | %s | %s | [pack](../%s) |" % (i["name"] or i["entity_id"], i["kind"], i["completeness"] * 100,
                  i["parent"] or "-", ", ".join(i["children"]) or "-", i["pack"]))
    write_new(os.path.join(out, "kb", "INDEX.json"), json.dumps({"packs": index, "unclassified": skipped}, indent=1), out, counters)
    write_new(os.path.join(out, "kb", "INDEX.md"), "\n".join(md) + "\n", out, counters)
    return index, skipped, counters


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--content")
    ap.add_argument("--frameworks", default="config/entity-frameworks.json")
    a = ap.parse_args(argv)
    try:
        report = load_json(a.report)
        if not isinstance(report, dict) or not isinstance(report.get("proposals"), list):
            raise ValueError("report must hold a proposals list (output of entity_resolve.py)")
        for p in report["proposals"]:
            if not isinstance(p, dict) or not isinstance(p.get("id"), str):
                raise ValueError("every proposal must be an object with a string id")
            if p.get("status") == "proposed" and not isinstance(p.get("kind"), str):
                raise ValueError("proposal %s has no kind" % p["id"])
            if not isinstance(p.get("sections", {}), dict) or not isinstance(p.get("issues", []), list):
                raise ValueError("proposal %s has malformed sections or issues" % p["id"])
        os.makedirs(a.out, exist_ok=True)
        index, skipped, counters = build(report, load_json(a.frameworks), a.out, a.content)
    except (OSError, ValueError, KeyError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(json.dumps({"packs": len(index), "unclassified_not_packed": skipped, "files": counters}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
