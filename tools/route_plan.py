"""TOOL-ROUTE-001: propose where each item is filed (documentation, general files, artifacts, project packs).

Standard library only. Reads config/filing-routes.json and a list of items; writes a plan. It never moves,
copies or deletes anything, and an item it cannot route is listed as unrouted with the reason (never guessed).

    python tools/route_plan.py --items ITEMS.json [--routes config/filing-routes.json] [--out PLAN.json]

Each item: {"path": "...", "class": "documentation|general_unorganised|archive_to_unpack|artifact|project_pack",
            "location": "PID-XXX", "project_id": "...", "signoff": true}. Exit 0 plan written; 1 some items unrouted or held;
2 unreadable or malformed input (nothing written).
"""
import argparse
import json
import os
import re
import sys
import tempfile

PID = re.compile(r"^PID-[A-Z0-9]+$")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def route_one(item, routes):
    """Return (destination or None, status, reason)."""
    cls = item.get("class")
    rule = routes.get(cls)
    if rule is None:
        return None, "unrouted", "no or unknown class: classify it first (never guessed)"
    for need in rule.get("needs", []):
        if need == "signoff" and item.get("signoff") is not True:
            return None, "held", "awaiting sign-off"
        if need == "location":
            if not isinstance(item.get("location"), str) or not PID.match(item["location"]):
                return None, "unrouted", "documentation needs a valid location PID"
        elif need not in ("signoff",) and not item.get(need):
            return None, "unrouted", "missing " + need
    dest = item["location"] if cls == "documentation" else rule["to"]
    return dest, "routed", rule["note"]


def build_plan(items, routes):
    plan = []
    for it in items:
        dest, status, reason = route_one(it, routes)
        plan.append({"path": it["path"], "class": it.get("class"), "destination": dest, "status": status, "reason": reason})
    return plan


def write_atomic(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--items", required=True)
    ap.add_argument("--routes", default="config/filing-routes.json")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        items = load_json(a.items)
        if not isinstance(items, list) or not all(isinstance(i, dict) and isinstance(i.get("path"), str) for i in items):
            raise ValueError("items must be a list of objects with a string path")
        routes = load_json(a.routes).get("routes")
        if not isinstance(routes, dict):
            raise ValueError("routes file has no routes object")
        plan = build_plan(items, routes)
        if a.out:
            write_atomic(a.out, plan)
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    counts = {}
    for p in plan:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    print(json.dumps(counts, indent=1))
    return 0 if set(counts) <= {"routed"} else 1


if __name__ == "__main__":
    sys.exit(main())
