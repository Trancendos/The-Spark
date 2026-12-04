"""FN-GOV-BOUND-001: enforce module-domain boundaries from config/boundaries.json.

Parses every spark/**/*.py with ast (never imports it), assigns each module to a domain
by longest-prefix match and reports imports that cross a domain boundary without being
declared in may_import. The composition root may import anything. Modules that match no
domain are reported so new code cannot silently escape the rules.

CLI: python -m spark.governance.boundaries   (exit 1 on any violation)
"""
from __future__ import annotations

import ast
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "config" / "boundaries.json"


@dataclass(frozen=True)
class Violation:
    code: str  # BOUND-001 cross-domain import, BOUND-002 unassigned module, BOUND-003 unparseable module
    module: str
    imported: str
    detail: str


def module_name(path: Path, root: Path) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imports_of(path: Path, mod: str) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))  # caller handles OSError/SyntaxError
    pkg = mod if path.name == "__init__.py" else mod.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - (node.level - 1)]
                prefix = ".".join(base + ([node.module] if node.module else []))
            else:
                prefix = node.module or ""
            found.add(prefix)
            # "from spark.services import turings_hub" imports a submodule, not just a package
            found.update(f"{prefix}.{a.name}" for a in node.names if a.name != "*")
    return {i for i in found if i.startswith("spark")}


def domain_of(mod: str, domains: dict) -> str | None:
    best, best_len = None, -1
    for name, spec in domains.items():
        for prefix in spec["modules"]:
            if (mod == prefix or mod.startswith(prefix + ".")) and len(prefix) > best_len:
                best, best_len = name, len(prefix)
    return best


def check(config: dict | None = None, root: Path = ROOT) -> list[Violation]:
    if config is None:
        try:
            config = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SystemExit(f"cannot load boundary config {DEFAULT_CONFIG.name}: {type(exc).__name__}") from exc
    cfg = config
    domains, rooted = cfg["domains"], set(cfg["composition_root"])
    allowed_exc = {(e["module"], e["imports"]) for e in cfg.get("known_exceptions", [])}
    out: list[Violation] = []
    for path in sorted((root / "spark").rglob("*.py")):
        mod = module_name(path, root)
        if mod == "spark" or mod in rooted:
            continue
        src = domain_of(mod, domains)
        if src is None:
            out.append(Violation("BOUND-002", mod, "", "module belongs to no domain; add it to config/boundaries.json"))
            continue
        try:
            imported = imports_of(path, mod)
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            out.append(Violation("BOUND-003", mod, "", f"cannot parse: {type(exc).__name__}"))
            continue
        for imp in sorted(imported):
            dst = domain_of(imp, domains)
            if dst is None or dst == src or dst in domains[src]["may_import"]:
                continue
            if (mod, imp) in allowed_exc:
                continue
            out.append(Violation("BOUND-001", mod, imp, f"{src} must not import {dst}"))
    return out


def main() -> int:
    bad = check()
    for v in bad:
        print(f"{v.code} {v.module} -> {v.imported or '-'}: {v.detail}", file=sys.stderr)
    print(f"boundaries: {'FAIL' if bad else 'PASS'} ({len(bad)} violation(s))")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
