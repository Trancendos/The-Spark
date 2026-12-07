"""TOOL-NAMEREG-001 - one canonical register of names and IDs, reconciled against the other sources.

Read-only on its inputs, standard library only.

  build   Parse the "Full Entity Table" of Tranc3's PLATFORM_ENTITIES.md (the stated authority for
          identity) into a register: every Location (PID), Lead AI (AID), Agent (SID) and Bot (NID),
          validate the IDs, then reconcile against the EA workbook service inventory and the
          Location catalogue and list every disagreement.
  audit   Scan a directory for non-canonical spellings listed in config/name-aliases.json.

    python tools/name_registry.py build --entities PLATFORM_ENTITIES.md --inventory 02_service_inventory.csv \
        --catalogue docs/architecture/LOCATION-CATALOGUE.md [--json OUT] [--md OUT]
    python tools/name_registry.py audit --aliases config/name-aliases.json --root . [--strict]

A disagreement is a fact to decide, not an error to auto-fix: nothing is renamed by this tool.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
TEXT_EXT = {".md", ".py", ".ts", ".tsx", ".js", ".json", ".yml", ".yaml", ".txt", ".toml", ".csv"}
_ID = re.compile(r"^(?P<name>.*\S)\s*\((?P<id>(?P<kind>AID|SID|NID)-(?P<code>[A-Z0-9]{3})-(?P<seq>\d{2}))\)\s*$")
_PID = re.compile(r"^PID-(?P<code>[A-Z0-9]{3})$")
KIND_TYPE = {"AID": "ai", "SID": "agent", "NID": "bot"}
EXPECT_KIND = {"lead": "AID", "agent": "SID", "bot": "NID"}


class RegistryError(Exception):
    """An input cannot be read or is not in the expected shape."""


def _read(path: str) -> str | None:
    try:
        with open(path, "rb") as fh:
            return fh.read(8_000_000).decode("utf-8", "replace")
    except OSError:
        return None


def _need(path: str, what: str) -> str:
    text = _read(path)
    if text is None:
        raise RegistryError(f"cannot read {what}: {path}")
    return text


def norm(name: str) -> str:
    """Comparison key: lower case, letters and digits only, so punctuation and spacing do not matter."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def same_name(a: str, b: str) -> bool:
    """Equal after dropping parenthetical notes and punctuation. Never a substring match: 'Ann' is not 'Annette'."""
    strip = lambda x: norm(re.sub(r"\(.*?\)", "", str(x)))  # noqa: E731
    return strip(a) == strip(b)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_entity_table(md: str) -> list[dict]:
    """Rows of the Full Entity Table as Location dicts. Raises RegistryError if the table is missing."""
    start = md.find("## Full Entity Table")
    if start < 0:
        raise RegistryError("no '## Full Entity Table' section found")
    rows = []
    for line in md[start:].splitlines()[1:]:
        if line.startswith("---") or (rows and not line.startswith("|") and line.strip() and not line.startswith(">")):
            break
        if not line.startswith("|"):
            continue
        c = [x.strip("* ").strip() for x in _cells(line)]
        if not c[0].startswith("PID-"):
            continue
        rows.append(c)
    if not rows:
        raise RegistryError("the Full Entity Table has no rows")
    out = []
    for c in rows:
        loc = {"pid": c[0], "name": c[1] if len(c) > 1 else "", "pillar": c[2] if len(c) > 2 else "",
               "lead_raw": c[3] if len(c) > 3 else "", "primes_raw": c[4] if len(c) > 4 else "", "problems": [], "entities": []}
        if len(c) < 11:
            loc["problems"].append(f"row has {len(c)} cells, expected 11")
            out.append(loc)  # keep the Location so the problem is reported, never silently dropped
            continue
        for tier, cell in (("lead", c[3]), ("agent", c[5]), ("agent", c[6]), ("bot", c[7]), ("bot", c[8]), ("bot", c[9]), ("bot", c[10])):
            m = _ID.match(cell)
            if not m:
                loc["problems"].append(f"{tier} cell has no valid ID: {cell[:50]!r}")
                continue
            if KIND_TYPE[m["kind"]] != {"lead": "ai", "agent": "agent", "bot": "bot"}[tier]:
                loc["problems"].append(f"{tier} cell expects {EXPECT_KIND[tier]} but holds {m['id']}")
                continue
            loc["entities"].append({"id": m["id"], "type": KIND_TYPE[m["kind"]], "name": m["name"].strip(), "location": c[0], "code": m["code"], "seq": int(m["seq"])})
        out.append(loc)
    return out


def validate(locations: list[dict]) -> list[str]:
    """ID-format and consistency findings for a parsed table."""
    findings: list[str] = []
    pids = Counter(l["pid"] for l in locations)
    findings += [f"duplicate PID {p}" for p, n in pids.items() if n > 1]
    ids: Counter = Counter()
    for l in locations:
        m = _PID.match(l["pid"])
        if not m:
            findings.append(f"{l['pid']}: not a valid PID")
            continue
        findings += [f"{l['pid']}: {p}" for p in l["problems"]]
        for e in l["entities"]:
            ids[e["id"]] += 1
            if e["code"] != m["code"]:
                findings.append(f"{e['id']} sits under {l['pid']} but carries code {e['code']}")
    findings += [f"duplicate ID {i}" for i, n in ids.items() if n > 1]
    return findings


def duplicate_names(locations: list[dict]) -> list[tuple[str, list[str]]]:
    """Names (agents and bots) used by more than one Location: unique IDs, ambiguous names."""
    seen: dict[str, list[str]] = defaultdict(list)
    for l in locations:
        for e in l["entities"]:
            if e["type"] in ("agent", "bot"):
                seen[norm(e["name"])].append(f"{e['name']} ({e['id']})")
    return sorted((k, v) for k, v in seen.items() if len(v) > 1)


def reconcile_inventory(locations: list[dict], inventory_csv: str) -> dict:
    """Compare the EA service inventory's identity columns with the entity table."""
    by_pid = {l["pid"]: l for l in locations}
    lead_by_pid = {l["pid"]: next((e["name"] for e in l["entities"] if e["type"] == "ai"), "") for l in locations}
    known_raw = {e["name"] for l in locations for e in l["entities"]} | {p.strip() for l in locations for p in re.split(r"[,&]", l["primes_raw"]) if p.strip()}
    rows = list(csv.DictReader(io.StringIO(inventory_csv)))
    if not rows or "PID" not in rows[0]:
        raise RegistryError("inventory needs a header with ServiceID and PID columns")
    res = {"services": len(rows), "no_pid": [], "unknown_pid": [], "lead_mismatch": [], "unknown_ai_name": [], "owner_variants": Counter()}
    for r in rows:
        sid, pid, ai = r.get("ServiceID", "?"), (r.get("PID") or "").strip(), (r.get("Tier3AI") or "").strip()
        if not pid:
            res["no_pid"].append(sid)
            continue
        if pid not in by_pid:
            res["unknown_pid"].append((sid, pid))
            continue
        lead = lead_by_pid[pid]
        if ai and not same_name(ai, lead):
            res["lead_mismatch"].append((sid, pid, ai, lead))
        if ai and ai != "Unmapped" and not any(same_name(ai, k) for k in known_raw):
            res["unknown_ai_name"].append((sid, ai))
    owners = [r.get("Owner", "") for r in rows]
    stems = defaultdict(set)
    for o in owners:
        stems[norm(re.sub(r"\(.*?\)", "", o))].add(o)
    res["owner_variants"] = {k: sorted(v) for k, v in stems.items() if len(v) > 1}
    return res


def reconcile_catalogue(locations: list[dict], catalogue_md: str) -> dict:
    """Compare the Location catalogue (PID, name, Prime, Lead AI) with the entity table."""
    by_pid = {l["pid"]: l for l in locations}
    cat = {}
    for line in catalogue_md.splitlines():
        if re.match(r"\|\s*\d+\s*\|", line):
            c = [x.strip("* ").strip() for x in _cells(line)]
            if len(c) >= 6:
                cat[c[2]] = {"name": c[1], "prime": c[4], "lead": c[5]}
    res = {"only_in_table": sorted(set(by_pid) - set(cat)), "only_in_catalogue": sorted(set(cat) - set(by_pid)), "name": [], "prime": [], "lead": []}
    for pid in sorted(set(by_pid) & set(cat)):
        loc, c = by_pid[pid], cat[pid]
        lead = next((e["name"] for e in loc["entities"] if e["type"] == "ai"), "")
        if norm(loc["name"]) != norm(c["name"]):
            res["name"].append((pid, loc["name"], c["name"]))
        if norm(re.sub(r"\(.*?\)", "", loc["primes_raw"])) != norm(re.sub(r"\(.*?\)", "", c["prime"])):
            res["prime"].append((pid, loc["primes_raw"], c["prime"]))
        if not same_name(lead, c["lead"]):
            res["lead"].append((pid, lead, c["lead"]))
    return res


def load_aliases(path: str) -> list[dict]:
    text = _need(path, "aliases")
    try:
        data = json.loads(text)["aliases"]
    except (ValueError, KeyError, TypeError):
        raise RegistryError("aliases file is not valid") from None
    seen = set()
    for a in data:
        if not isinstance(a, dict) or not isinstance(a.get("canonical"), str) or not isinstance(a.get("variants"), list) or not a["variants"] \
                or not all(isinstance(v, str) and v for v in a["variants"]):
            raise RegistryError(f"alias entry needs a canonical name and a non-empty list of variants: {str(a)[:60]}")
        if a["canonical"] in a["variants"]:
            raise RegistryError(f"{a['canonical']!r} is listed as a variant of itself")
        if a["canonical"] in seen:
            raise RegistryError(f"duplicate canonical name: {a['canonical']}")
        seen.add(a["canonical"])
    return data


def audit(root: str, aliases: list[dict], allow: tuple[str, ...] = (), skip: tuple[str, ...] = (), problems: list[str] | None = None) -> list[dict]:
    """Occurrences of non-canonical variants under ``root``. ``allow`` are path prefixes of append-only history,
    ``skip`` are files (such as the aliases file itself) that define variants and are not usage. Anything that
    could not be read is appended to ``problems`` so the caller can refuse to call the audit clean."""
    skipped = {os.path.abspath(p) for p in skip}
    problems = problems if problems is not None else []
    if not os.path.isdir(root):
        raise RegistryError(f"directory not found: {root}")
    pats = [(a["canonical"], v, re.compile(r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])")) for a in aliases for v in a["variants"]]
    hits: dict[tuple[str, str], dict] = {}
    for dirpath, dirs, files in os.walk(root, onerror=lambda exc: problems.append(f"cannot list a directory: {type(exc).__name__}")):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if os.path.splitext(name)[1].lower() not in TEXT_EXT:
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if os.path.abspath(path) in skipped:
                continue
            text = _read(path)
            if text is None:
                problems.append(f"cannot read {rel}")
                continue
            for canon, variant, pat in pats:
                n = len(pat.findall(text))
                if n:
                    h = hits.setdefault((canon, variant), {"canonical": canon, "variant": variant, "count": 0, "allowed": 0, "files": []})
                    h["allowed" if any(rel.startswith(p) for p in allow) else "count"] += n
                    if len(h["files"]) < 5:
                        h["files"].append(rel)
    return sorted(hits.values(), key=lambda h: (-h["count"], h["canonical"]))


def registry(locations: list[dict]) -> dict:
    ents = [{"id": l["pid"], "type": "location", "name": l["name"], "pillar": l["pillar"], "prime": l["primes_raw"]} for l in locations]
    ents += [e | {"code": e["code"]} for l in locations for e in l["entities"]]
    counts = Counter(e["type"] for e in ents)
    return {"source": "PLATFORM_ENTITIES.md Full Entity Table", "counts": dict(counts), "entities": ents}


def to_markdown(locs: list[dict], problems: list[str], inv: dict | None, cat: dict | None, dups: list) -> str:
    n = Counter(e["type"] for l in locs for e in l["entities"])
    out = ["<!-- GENERATED by tools/name_registry.py - do not edit by hand -->", "# Name and ID reconciliation (TOOL-NAMEREG-001)", "",
           f"Authority: Tranc3 `PLATFORM_ENTITIES.md` Full Entity Table. {len(locs)} Locations, {n['ai']} Lead AIs, {n['agent']} agents, {n['bot']} bots.",
           "Disagreements below are facts for the owner to decide; nothing was renamed.", "",
           f"## ID validation ({len(problems)} finding(s))", ""]
    out += [f"- {p}" for p in problems] or ["- none: every ID is well-formed, unique and sits under its own Location code."]
    out += ["", f"## Agent and bot names used in more than one Location ({len(dups)}): IDs are unique, names are not", ""]
    out += [f"- {', '.join(v)}" for _, v in dups] or ["- none"]
    if inv:
        out += ["", f"## EA service inventory ({inv['services']} services) against the entity table", "",
                f"- No PID: **{len(inv['no_pid'])}** services ({', '.join(inv['no_pid'][:12])}{'...' if len(inv['no_pid']) > 12 else ''})",
                f"- PID not in the table: {len(inv['unknown_pid'])} {[f'{s}={p}' for s, p in inv['unknown_pid'][:12]]}", f"- Tier3AI differs from the Location's Lead AI: {len(inv['lead_mismatch'])}"]
        out += [f"  - {s} ({p}): inventory says `{a}`, table says `{b}`" for s, p, a, b in inv["lead_mismatch"][:15]]
        out += [f"- Tier3AI name found nowhere in the table: {len(inv['unknown_ai_name'])}"] + [f"  - {s}: `{a}`" for s, a in inv["unknown_ai_name"][:15]]
        out += [f"- Same owner spelled differently: {len(inv['owner_variants'])}"] + [f"  - {v}" for v in inv["owner_variants"].values()]
    if cat:
        out += ["", "## Location catalogue against the entity table", "", f"- PIDs only in the table: {cat['only_in_table'] or 'none'}",
                f"- PIDs only in the catalogue: {cat['only_in_catalogue'] or 'none'}", f"- Name differs: {len(cat['name'])}", f"- Prime differs: {len(cat['prime'])}", f"- Lead AI differs: {len(cat['lead'])}"]
        out += [f"  - {k} {p}: table `{a}`, catalogue `{b}`" for k, items in (("name", cat["name"]), ("prime", cat["prime"]), ("lead", cat["lead"])) for p, a, b in items[:12]]
    return "\n".join(out) + "\n"


def _write(path: str, text: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError as exc:
        raise RegistryError(f"cannot write {path}: {type(exc).__name__}") from exc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--entities", required=True)
    b.add_argument("--inventory")
    b.add_argument("--catalogue")
    b.add_argument("--json")
    b.add_argument("--md")
    a = sub.add_parser("audit")
    a.add_argument("--aliases", required=True)
    a.add_argument("--root", required=True)
    a.add_argument("--allow", action="append", default=[], help="path prefix of append-only history to count separately")
    a.add_argument("--strict", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build":
            locs = parse_entity_table(_need(args.entities, "entity map"))
            problems = validate(locs)
            inv = reconcile_inventory(locs, _need(args.inventory, "inventory")) if args.inventory else None
            cat = reconcile_catalogue(locs, _need(args.catalogue, "catalogue")) if args.catalogue else None
            if args.json:
                _write(args.json, json.dumps(registry(locs), indent=1, ensure_ascii=False) + "\n")
            report = to_markdown(locs, problems, inv, cat, duplicate_names(locs))
            if args.md:
                _write(args.md, report)
            elif inv or cat:
                print(report)
            print(f"{len(locs)} Locations; {sum(len(l['entities']) for l in locs)} entities; {len(problems)} ID finding(s)")
            return 1 if problems else 0
        problems: list[str] = []
        hits = audit(args.root, load_aliases(args.aliases), tuple(args.allow), (args.aliases,), problems)
        for p in problems[:10]:
            print(f"incomplete: {p}", file=sys.stderr)
        for h in hits:
            print(f"{h['count']:5} (+{h['allowed']} in history)  {h['variant']!r} -> {h['canonical']!r}  e.g. {', '.join(h['files'][:2])}")
        total = sum(h["count"] for h in hits)
        print(f"{total} non-canonical occurrence(s) outside allowed history")
        if problems:
            return 2  # a scan that could not read everything must not look clean
        return 1 if (args.strict and total) else 0
    except RegistryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
