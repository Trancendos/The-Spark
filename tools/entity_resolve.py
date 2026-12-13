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
    for o in observations:  # start from explicit labels only; parent-dependent rules settle below
        o["_kind"] = (o.get("labels") or {}).get("kind")
    # Recompute every kind from the previous pass until nothing changes, so the result does not depend on
    # the order the observations arrive in (a child can be seen before the parent that classifies it).
    for _ in range(len(observations) + 1):
        found = {o["id"]: kind_of(o, rules, set(known), by_id) for o in observations}
        if all(o["_kind"] == found[o["id"]][0] for o in observations):
            break
        for o in observations:
            o["_kind"] = found[o["id"]][0]
    ents = {}
    for o in observations:
        kind, how, ev = kind_of(o, rules, set(known), by_id)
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

    state = {}

    def section_state(eid):
        """filled / inherited / missing for one entity; inheritance reads each ancestor's effective sections."""
        if eid in state:
            return state[eid]
        state[eid] = {"filled": [], "inherited": {}, "missing": []}  # cycle guard
        e = ents[eid]
        obs = by_id.get(eid) or {}
        have = set(filled.get(eid, [])) | set((obs.get("labels") or {}).get("sections", []))
        res = {"filled": [], "inherited": {}, "missing": []}
        anc = ancestors(eid)
        for s in frameworks["kinds"][e["kind"]]["sections"]:
            if s["id"] in have:
                res["filled"].append(s["id"])
                continue
            src = next(((a, f) for a in anc for f in s.get("from", []) if f in effective(a)), None)
            if src:
                res["inherited"][s["id"]] = "%s:%s" % src
            else:
                res["missing"].append(s["id"])
        state[eid] = res
        return res

    def effective(aid):
        """Section ids an ancestor holds: supplied, labelled, or itself inherited."""
        base = set(filled.get(aid, [])) | set(((by_id.get(aid) or {}).get("labels") or {}).get("sections", []))
        e = ents.get(aid)
        if e and e.get("kind") in frameworks["kinds"]:
            r = section_state(aid)
            base |= set(r["filled"]) | set(r["inherited"])
        return base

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
        # Only Locations created from the registry may point at a synthetic "pillar:<name>" parent.
        synthetic_ok = e["how"] == "registry" and str(e["parent"]).startswith("pillar:")
        if need and (not e["parent"] or not (par or synthetic_ok)):
            e["issues"].append("parent_missing")
        if par and par.get("kind") in tiers and e["kind"] in tiers and tiers[e["kind"]] <= tiers[par["kind"]]:
            e["issues"].append("tier_violation")
        if par:
            kids.setdefault(par["id"], []).append(e["kind"])
        e["sections"] = section_state(e["id"])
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
        if not isinstance(obs, list) or not all(isinstance(o, dict) and isinstance(o.get("id"), str) for o in obs):
            raise ValueError("observations must be a list of objects with a string id")
        if not all(isinstance(o.get("labels") or {}, dict) and isinstance((o.get("labels") or {}).get("sections", []), list)
                   for o in obs):
            raise ValueError("observation labels must be an object (sections, when given, a list)")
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
