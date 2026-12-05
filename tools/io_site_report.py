"""Per-site report (stdlib only): for every I/O call, the handler that catches it and what the handler does.
Usage: python -I tools/io_site_report.py FILE...   (markdown table on stdout; exit 1 if a site has no direct handler)
Outcomes: raises <Name> | degrades (returns/continues/assigns) | swallows (pass) | NO HANDLER (relies on callers).
A direct handler is a try/except in the same function; sites covered only through callers are marked as such."""
import ast
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from io_chain_check import handlers, is_io  # noqa: E402  (same directory, stdlib-only)


def _name(f):
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def _outcome(handler):
    raised = [_name(n.exc.func) if isinstance(n.exc, ast.Call) else _name(n.exc)
              for n in ast.walk(handler) if isinstance(n, ast.Raise) and n.exc is not None]
    if raised:
        return "raises " + "/".join(sorted(set(r for r in raised if r)))
    if any(isinstance(n, ast.Raise) for n in ast.walk(handler)):
        return "re-raises"
    body = handler.body
    if all(isinstance(b, ast.Pass) for b in body):
        return "swallows (pass)"
    return "degrades (returns/continues/assigns)"


def report(path):
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        print(f"### {path}\n\ncannot analyse ({type(exc).__name__})\n")
        return 1
    rows, missing = [], 0

    def visit(node, fn, tries):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in node.body:
                visit(child, node.name, [])
            return
        if isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            for child in node.body:
                visit(child, fn, tries + [node])
            for part in (node.handlers, node.orelse, node.finalbody):
                for child in part:
                    visit(child, fn, tries)
            return
        if isinstance(node, ast.Call) and is_io(node):
            name = _name(node.func)
            outcome = None
            hlines = []
            for t in reversed(tries):
                for h in t.handlers:
                    types = h.type.elts if isinstance(h.type, ast.Tuple) else ([h.type] if h.type else [ast.Name(id="BaseException")])
                    caught = {_name(x) for x in types}
                    if caught & handlers(name):
                        outcome = f"{'/'.join(sorted(caught))} -> {_outcome(h)}"
                        hlines = sorted({n.lineno for n in ast.walk(h) if hasattr(n, "lineno")} - {h.lineno})
                        break
                if outcome:
                    break
            rows.append((node.lineno, name, fn, outcome, hlines))
        for child in ast.iter_child_nodes(node):
            visit(child, fn, tries)

    for top in tree.body:
        visit(top, "<module>", [])
    ran = (COVERAGE or {}).get(path)
    print(f"### {path}\n\n| line | call | in | handler -> outcome | handler run by a test |\n|---|---|---|---|---|")
    for ln, name, fn, outcome, hlines in rows:
        if outcome is None:
            missing += 1
        if ran is None:
            tested = "n/a (no coverage data)"
        elif outcome is None:
            tested = "n/a (helper; see callers)"
        else:
            tested = "yes" if any(l in ran for l in hlines) else "NO"
        print(f"| {ln} | {name} | {fn} | {outcome or 'NO DIRECT HANDLER (relies on callers)'} | {tested} |")
    print()
    return missing


COVERAGE = None
if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--coverage"]:  # coverage.py JSON (coverage json -o FILE): marks whether each handler body ran in a test
        import json
        try:
            with open(args[1], encoding="utf-8") as fh:
                COVERAGE = {k: set(v.get("executed_lines", [])) for k, v in json.load(fh)["files"].items()}
        except (OSError, ValueError, KeyError) as exc:
            print(f"cannot read coverage data ({type(exc).__name__})")
            sys.exit(1)
        args = args[2:]
    sys.exit(1 if sum(report(p) for p in args) else 0)
