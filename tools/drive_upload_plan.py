"""TOOL-DRIVEPLAN-001: map each Location profile to its Drive Location folder.

Reads the merged Drive listing, the Master Framework copy and docs/locations/*.md.
Only a Location whose Drive folder is unique, writable and under the matching
pillar is planned; every other Location is reported with a reason, never guessed.
Read-only against Drive. Exit 0 ok, 2 on unreadable or malformed input
(no partial plan is written)."""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile

FOLDER = "application/vnd.google-apps.folder"
PILLAR_MAP = {
    "Architectural": "Architectural", "Commercial / Financial": "Financial",
    "Creativity": "Creativity", "Development (Code)": "Development",
    "Knowledge": "Knowledge", "Security": "Security", "DevOps": "DevOps",
    "Wellbeing": "Wellbeing",
}


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("the", ""))


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def read_json(path):
    """Return parsed JSON. Raises OSError / ValueError."""
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sha256_of(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def folder_chain(item, by_id, root_id, limit=40):
    """Titles from root's child down to item, or None if it is not under root."""
    titles, cur = [], item
    for _ in range(limit):
        if cur is None:
            return None
        titles.append(cur["title"])
        if cur.get("parentId") == root_id:
            return list(reversed(titles))
        cur = by_id.get(cur.get("parentId"))
    return None


def location_folders(files, root_id):
    """Map norm(name) -> list of (pillar, title, id, can_add) for Pillars/<pillar>/<name>."""
    by_id = {f["id"]: f for f in files}
    found = {}
    for f in files:
        if f.get("mimeType") != FOLDER:
            continue
        chain = folder_chain(f, by_id, root_id)
        if chain and len(chain) == 3 and chain[0] == "Pillars":
            can_add = bool(f.get("capabilities", {}).get("canAddChildren"))
            found.setdefault(norm(chain[2]), []).append((chain[1], chain[2], f["id"], can_add))
    return found


def build_plan(files, locations, root_id, profile_dir):
    """Return (plan, skipped). Raises OSError if a profile cannot be read."""
    cands = location_folders(files, root_id)
    plan, skipped = [], []
    for loc in locations:
        name = loc["Location / Environment"]
        hits = cands.get(norm(name), [])
        if len(hits) != 1:
            skipped.append({"name": name, "reason": "no unique Drive Location folder (%d found)" % len(hits)})
            continue
        pillar, title, fid, can_add = hits[0]
        want = PILLAR_MAP.get(loc["Pillar / Category"])
        if want != pillar:
            skipped.append({"name": name, "reason": "pillar mismatch: Master=%s Drive=%s" % (loc["Pillar / Category"], pillar)})
            continue
        if not can_add:
            skipped.append({"name": name, "reason": "folder not writable"})
            continue
        path = os.path.join(profile_dir, slug(name) + ".md")
        plan.append({"name": name, "slug": slug(name), "pillar": pillar, "drive_title": title,
                     "folder_id": fid, "path": path, "sha256": sha256_of(path)})
    return plan, skipped


def write_atomic(path, payload):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(payload, out, indent=1)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", required=True, help="merged Drive listing (JSON list)")
    ap.add_argument("--master", default="config/master-framework-locations.json")
    ap.add_argument("--root-id", required=True, help="Drive id of the Locations root folder")
    ap.add_argument("--profiles", default="docs/locations")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        files = read_json(args.files)
        master = read_json(args.master)
        locations = master.get("locations") if isinstance(master, dict) else None
        if not isinstance(files, list) or not isinstance(locations, list):
            raise ValueError("expected a file list and a master 'locations' list")
        plan, skipped = build_plan(files, locations, args.root_id, args.profiles)
        write_atomic(args.out, {"plan": plan, "skipped": skipped})
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("planned %d; skipped %d" % (len(plan), len(skipped)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
