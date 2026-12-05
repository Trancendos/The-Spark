"""FN-GOV-SPLIT-001: validate config/split-map.json and render it as Markdown.

CLI: python -m spark.governance.splitmap [--tranc3 PATH] [--markdown]
With --tranc3 every listed Tranc3 path is checked to exist, so the map cannot drift
from the real tree unnoticed. Spark-internal paths are always checked against this repo.
"""
from __future__ import annotations


import argparse
import json
import sys
from pathlib import Path


def _safe_exists(path: Path) -> bool:
    """Exists, or False when the path cannot be inspected (this domain may not import spark.core)."""
    try:
        return path.exists()
    except OSError:
        return False

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = ROOT / "config" / "split-map.json"
PHASES = ("now", "later", "stays")


def load(path: Path | None = None) -> dict:
    target = path or DEFAULT_PATH
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot load split map {target}: {exc}") from exc


def _exists(base: Path, rel: str) -> bool:
    return _safe_exists(base / rel.rstrip("/"))


def validate(data: dict, tranc3: Path | None = None, spark_root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    seen: dict[tuple[str, str], str] = {}
    for target, spec in data["targets"].items():
        for mv in spec["moves"]:
            path, phase = mv["path"], mv["phase"]
            if phase not in PHASES:
                errors.append(f"{target}: {path}: unknown phase {phase!r}")
            if mv.get("source") not in ("owner-decided", "proposed"):
                errors.append(f"{target}: {path}: source must be owner-decided or proposed")
            key = (target, path)
            if key in seen:
                errors.append(f"{target}: {path}: listed twice")
            seen[key] = phase
            if path.startswith("spark/"):
                if not _exists(spark_root, path):
                    errors.append(f"{target}: {path}: not found in this repository")
            elif tranc3 is not None and not _exists(tranc3, path):
                errors.append(f"{target}: {path}: not found in Tranc3 checkout")
    # one path may move to two targets only if the phases differ (portal now / gate later)
    by_path: dict[str, list[tuple[str, str]]] = {}
    for (target, path), phase in seen.items():
        by_path.setdefault(path, []).append((target, phase))
    for path, owners in by_path.items():
        phases = [p for _, p in owners]
        if len(owners) > 1 and len(set(phases)) != len(phases):
            errors.append(f"{path}: claimed by {[t for t, _ in owners]} in the same phase")
    for loc, path in data["unassigned_locations"].items():
        claimed = [t for (t, p) in seen if p == path]
        if claimed:
            errors.append(f"unassigned location {loc} ({path}) is also assigned to {claimed}")
        if tranc3 is not None and not _exists(tranc3, path):
            errors.append(f"unassigned location {loc}: {path} not found in Tranc3 checkout")
    for path in data["stays_in_tranc3"]:
        claimed = [t for (t, p) in seen if p.rstrip("/") == path.rstrip("/")]
        if claimed:
            errors.append(f"stays_in_tranc3 path {path} is also claimed by {claimed}")
        if tranc3 is not None and not _exists(tranc3, path):
            errors.append(f"stays_in_tranc3: {path} not found in Tranc3 checkout")
    for mod in data["spark_modules"]["core"]:
        if not _exists(spark_root, mod):
            errors.append(f"spark core module {mod} not found")
    return errors


def to_markdown(data: dict) -> str:
    out = ["<!-- GENERATED from config/split-map.json by spark.governance.splitmap; edit the JSON -->",
           "# Repository split map", "",
           f"Map `{data['meta']['id']}` v{data['meta']['version']}, generated {data['meta']['generated']}.", "",
           data["meta"]["authority"], "",
           "## Targets", ""]
    for target, spec in data["targets"].items():
        exists = "exists" if spec["exists"] else "**to be created**"
        out += [f"### {target} ({exists})", "", "| Path | Phase | Source | Note |", "|---|---|---|---|"]
        for mv in spec["moves"]:
            out.append(f"| `{mv['path']}` | {mv['phase']} | {mv['source']} | {mv.get('note', '')} |")
        out.append("")
    out += ["## Stays in Tranc3", ""] + [f"- `{p}`" for p in data["stays_in_tranc3"]]
    out += ["", "## Locations with no target repository yet (code stays in Tranc3)", "",
            "| Location | Starts at |", "|---|---|"]
    out += [f"| {k} | `{v}` |" for k, v in data["unassigned_locations"].items()]
    sm = data["spark_modules"]
    out += ["", "## This repository's own modules", "", sm["note"], "",
            "- **Core (stays):** " + ", ".join(f"`{m}`" for m in sm["core"]),
            "- **Turing's Hub:** " + ", ".join(f"`{m}`" for m in sm["turings_hub"]["modules"]) + f" → {sm['turings_hub']['target']}",
            "- **Avatar / embodiment:** " + ", ".join(f"`{m}`" for m in sm["avatar"]["modules"]) + f" → {sm['avatar']['target']}",
            "", "## Rules", ""] + [f"- {r}" for r in data["meta"]["rules"]]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="splitmap")
    ap.add_argument("--tranc3", type=Path)
    ap.add_argument("--markdown", action="store_true")
    args = ap.parse_args(argv)
    data = load()
    errs = validate(data, args.tranc3)
    if args.markdown:
        sys.stdout.write(to_markdown(data))
    for e in errs:
        print("ERROR", e, file=sys.stderr)
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
