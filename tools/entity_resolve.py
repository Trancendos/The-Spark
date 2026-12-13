"""TOOL-ENTITY-001: turn discovery observations into proposed, framework-checked platform entities.

Standard library only; reads files, never touches the network, never writes a registry.

    python tools/entity_resolve.py --observations OBS.json [--filled FILLED.json] [--json OUT]

Each observation (an app, server, service, port) is classified as a Location, Sub-Location, AI, Agent, Bot
and so on from an explicit label or an ordered rule; anything else stays 'unclassified' (never guessed).
Its framework sections are then filled top down: a section is 'filled', 'inherited' from the nearest
ancestor that has it, or 'missing'. Tier rules are checked (a child must sit below its parent; an AI
manages at most 1 Agent and 3 Bot types). The output is a proposal for a Prime or human to approve.
Exit 0 ok; 1 errors found in the proposals; 2 unreadable or malformed input (no output written).
"""
import argparse
import json
import os
import re
import sys
import tempfile

DEFAULTS = ("config/entity-frameworks.json", "config/entity-discovery-rules.json", "config/entity-registry.json")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def kind_of(obs, rules, known_pids, by_id):
    """Return (kind, how, evidence); explicit label first, then ordered rules, else unclassified."""
    labels = obs.get("labels") or {}
    if labels.get("kind"):
        return labels["kind"], "explicit", "label kind"
    for r in rules["rules"]:
        if r.get("when") == "has_location_parent":
            par = by_id.get(obs.get("parent")) or {}
            if obs.get("parent") in known_pids or (par.get("labels") or {}).get("kind") == "location" or par.get("_kind") == "location":
                return r["kind"], "rule", r["evidence"]
        elif r.get("label_pid") and labels.get("pid") in known_pids:
            return r["kind"], "rule", r["evidence"]
        elif r.get("name") and re.search(r["name"], str(obs.get("name", "")), re.I):
            return r["kind"], "rule", r["evidence"]
    return None, "none", "no explicit label and no rule matched"


def resolve(observations, frameworks, rules, registry, filled):
    known = {e["id"]: e for e in registry.get("entities", []) if e.get("type") == "location"}
    by_id = {o["id"]: o for o in observations}
    for o in observations:  # first pass so parent lookups can see a kind
        o["_kind"] = (o.get("labels") or {}).get("kind")
    ents = {}
    for o in observations:
        kind, how, ev = kind_of(o, rules, set(known), by_id)
        o["_kind"] = kind
        ents[o["id"]] = {"id": o["id"], "name": o.get("name"), "kind": kind, "how": how, "evidence": ev,
                         "parent": o.get("parent"), "issues": []}
    for pid, e in known.items():
        ents.setdefault(pid, {"id": pid, "name": e["name"], "kind": "location", "how": "registry", "evidence": "catalogue",
                              "parent": "pillar:" + str(e.get("pillar")), "issues": []})
    chain, tiers = frameworks["chain"], frameworks["tier"]

    def ancestors(eid):
        out, seen = [], set()
        while eid and eid not in seen:
            seen.add(eid)
            e = ents.get(eid)
            eid = e["parent"] if e else None
            if eid:
                out.append(eid)
        return out + ["ecosystem"]

    kids = {}
    for e in ents.values():
        if e["kind"] is None:
            e["status"] = "unclassified"
            continue
        if e["kind"] not in frameworks["kinds"]:
            e["issues"].append("kind_unknown")
            e["status"] = "unclassified"
            continue
        e["status"] = "proposed"
        need = chain.get(e["kind"])
        par = ents.get(e["parent"]) if e["parent"] else None
        if need and e["parent"] and not (par or str(e["parent"]).startswith("pillar:")):
            e["issues"].append("parent_missing")
        elif need and not e["parent"]:
            e["issues"].append("parent_missing")
        if par and par.get("kind") in tiers and e["kind"] in tiers and tiers[e["kind"]] <= tiers[par["kind"]]:
            e["issues"].append("tier_violation")
        if par:
            kids.setdefault(par["id"], []).append(e["kind"])
        anc = ancestors(e["id"])
        have = set(filled.get(e["id"], [])) | set((next((o for o in observations if o["id"] == e["id"]), {}).get("labels") or {}).get("sections", []))
        res = {"filled": [], "inherited": {}, "missing": []}
        for s in frameworks["kinds"][e["kind"]]["sections"]:
            if s["id"] in have:
                res["filled"].append(s["id"])
                continue
            src = next(((a, f) for a in anc for f in s.get("from", []) if f in set(filled.get(a, []))), None)
            if src:
                res["inherited"][s["id"]] = "%s:%s" % src
            else:
                res["missing"].append(s["id"])
        e["sections"] = res
    for pid, ks in kids.items():
        if ents[pid].get("kind") == "ai" and (ks.count("agent") > 1 or ks.count("bot") > 3):
            ents[pid]["issues"].append("ai_roster_exceeded")
    return sorted(ents.values(), key=lambda x: x["id"])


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
    ap.add_argument("--observations", required=True)
    ap.add_argument("--filled")
    ap.add_argument("--frameworks", default=DEFAULTS[0])
    ap.add_argument("--rules", default=DEFAULTS[1])
    ap.add_argument("--registry", default=DEFAULTS[2])
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    try:
        obs = load_json(a.observations)
        if not isinstance(obs, list) or not all(isinstance(o, dict) and "id" in o for o in obs):
            raise ValueError("observations must be a list of objects with an id")
        if len({o["id"] for o in obs}) != len(obs):
            raise ValueError("duplicate observation ids")
        filled = load_json(a.filled) if a.filled else {}
        ents = resolve(obs, load_json(a.frameworks), load_json(a.rules), load_json(a.registry), filled)
        report = {"proposals": ents, "summary": {
            "total": len(ents), "unclassified": sum(1 for e in ents if e.get("status") == "unclassified"),
            "with_issues": sum(1 for e in ents if e["issues"]),
            "missing_sections": sum(len(e.get("sections", {}).get("missing", [])) for e in ents)}}
        if a.json:
            write_atomic(a.json, report)
    except (OSError, ValueError, KeyError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(json.dumps(report["summary"], indent=1))
    return 1 if report["summary"]["with_issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
