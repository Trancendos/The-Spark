"""TOOL-DRIVEMATRIX-001: per-Location status matrix from saved Drive pages, Master Framework rows and repo evidence.
Read-only on its inputs. Exit 0 ok, 2 on unreadable or malformed input (no partial output)."""
import argparse
import collections
import csv
import json
import os
import re
import sys
import tempfile

CODE_EXT = {".py", ".ts", ".tsx", ".js", ".ps1"}
DOC_EXT = {".md", ".docx", ".pdf", ".txt", ".html"}
DATA_EXT = {".xlsx", ".csv", ".json"}
ARC_EXT = {".zip", ".bundle", ".cab", ".pkg"}
SKELETON_MAX = 8
STUB_LINES = 300
HEADER = ["Location", "Pillar", "Lead AI (T3)", "Prime (T2)", "Drive folder state", "Drive items seen",
          "Drive docs", "Drive code files", "Drive data files", "Drive archives", "PID", "Repo path",
          "Repo code lines", "Own test files", "Dockerfile", "Developed (code>=300 lines)",
          "the-observatory files proposed", "Ready (measured)"]


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("the", ""))


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def drive_stats(items, root_id):
    """{(pillar, location): Counter} for items whose parent chain reaches root_id."""
    by = {f["id"]: f for f in items}
    stats = collections.defaultdict(collections.Counter)
    for f in items:
        chain, cur = [], f
        for _ in range(40):
            if cur is None:
                break
            chain.append(cur["title"])
            if cur.get("parentId") == root_id:
                break
            cur = by.get(cur.get("parentId"))
        else:
            continue
        if cur is None or len(chain) < 3:
            continue
        chain.reverse()
        loc = chain[2]
        ext = "folder" if f["mimeType"].endswith("folder") else os.path.splitext(f["title"])[1].lower()
        c = stats[loc]
        c["total"] += 1
        for key, group in (("code", CODE_EXT), ("docs", DOC_EXT), ("data", DATA_EXT), ("archives", ARC_EXT)):
            if ext in group:
                c[key] += 1
    return stats


def match_drive(name, stats):
    """Exact normalised name only; never a substring (a substring wrongly matched Sashas Photo Studio to The Studio)."""
    key = norm(name)
    for loc in stats:
        if norm(loc) == key:
            return loc
    return None


def build_rows(master, evidence, placement, stats):
    ev = {norm(e["name"]): e for e in evidence}
    placed = collections.Counter(p["pid"] for p in placement if p.get("pid"))
    rows = []
    for r in master:
        if not r or not r[0]:
            continue
        e = ev.get(norm(r[0]))
        dk = match_drive(r[0], stats)
        d = stats.get(dk) if dk else None
        total = d["total"] if d else None
        state = ("Not found in items read" if d is None else
                 "Skeleton" if total <= SKELETON_MAX else "Has content (%d items)" % total)
        loc_lines = e["code_loc"] if e else None
        dev = ("No evidence" if e is None else "Config only" if e["kind"] != "code" else
               "Yes" if loc_lines >= STUB_LINES else "Stub" if loc_lines > 0 else "No evidence")
        ready = ("Closest (tests NOT run, deployment NOT verified)"
                 if dev == "Yes" and e.get("compose") and e["own_tests"] > 0 and e.get("dockerfile")
                 else "Not evidenced")
        rows.append([r[0], r[1], r[2], r[5], state, total if d else "",
                     d["docs"] if d else "", d["code"] if d else "", d["data"] if d else "",
                     d["archives"] if d else "", e["pid"] if e else "", ",".join(e["paths"]) if e else "",
                     loc_lines if e else "", e["own_tests"] if e else "",
                     ("Yes" if e.get("dockerfile") else "No") if e else "", dev,
                     placed.get(e["pid"], 0) if e else 0, ready])
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True, help="merged Drive items json (list)")
    ap.add_argument("--root", required=True, help="Drive id of the Locations folder")
    ap.add_argument("--master", required=True, help="json list of Master sheet rows (header first)")
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--placement", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        items, master = _load(a.pages), _load(a.master)
        evidence, placement = _load(a.evidence), _load(a.placement)
        if not all(isinstance(x, list) for x in (items, master, evidence, placement)):
            raise ValueError("every input must be a JSON list")
        rows = build_rows(master[1:], evidence, placement, drive_stats(items, a.root))
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(a.out)))
        try:
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as out:
                w = csv.writer(out)
                w.writerow(HEADER)
                w.writerows(rows)
            os.replace(tmp, a.out)
        except OSError:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %d rows" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
