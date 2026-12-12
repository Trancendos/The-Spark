"""Per-site I/O error-handling check (stdlib only, no cost). Usage: python -I tools/io_chain_check.py FILE...
Reports every I/O call and whether it is inside a try that catches OSError/Exception, directly or through every caller (transitively).
Structural check only: typed-error behaviour is proven by the failure-injection tests."""
import ast, sys
IO={"urlopen","run","rmtree","mkdir","read_text","write_text","read_bytes","write_bytes","open","fdopen","mkstemp","replace","rename",
    "fsync","chmod","unlink","flock","exists","is_file","is_dir","stat","iterdir","listdir","scandir","touch"}
CATCH={"OSError","Exception","BaseException","IOError","EnvironmentError"}  # handlers that cover file/system I/O
CATCH_RUN=CATCH  # run must be guarded by OSError or Exception: a missing executable raises FileNotFoundError before any timeout or exit-status error
def is_io(node):
    """A call is an I/O site if its name is in IO. str.replace(old, new) (two arguments) is not; os.replace and Path.replace are."""
    n=cname(node.func)
    if n not in IO: return False
    if n=="replace" and isinstance(node.func,ast.Attribute) and getattr(node.func.value,"id","")!="os":
        return len(node.args)==1 and not node.keywords
    return True
def handlers(name): return CATCH_RUN if name=="run" else CATCH
def cname(f): return f.attr if isinstance(f,ast.Attribute) else getattr(f,"id","")
def analyse(path):
    try:
        with open(path, encoding="utf-8") as fh:
            tree=ast.parse(fh.read())
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        print(f"{path}: cannot analyse ({type(exc).__name__})")
        return 1
    sites=[]   # (lineno, name, enclosing_fn, wrapped_here)
    calls=[]   # (callee_name, lineno, enclosing_fn, wrapped_here)
    class V(ast.NodeVisitor):
        def __init__(s): s.fn=[]; s.t=[]
        def visit_FunctionDef(s,n):
            # The body runs later, from its callers: handlers around the definition do not protect it.
            s.fn.append(n.name); saved=s.t; s.t=[]
            for d in n.decorator_list: s.visit(d)
            for b in n.body: s.visit(b)
            s.t=saved; s.fn.pop()
        visit_AsyncFunctionDef=visit_FunctionDef
        def visit_Try(s,n):
            c=set()
            for h in n.handlers:
                ts=h.type.elts if isinstance(h.type,ast.Tuple) else ([h.type] if h.type else [ast.Name(id="BaseException")])
                c|={x.id if isinstance(x,ast.Name) else x.attr for x in ts}
            for b in n.body: s.t.append(c); s.visit(b); s.t.pop()
            for part in (n.handlers,n.orelse,n.finalbody):
                for b in part: s.visit(b)
        visit_TryStar=visit_Try
        def _rec(s,node):
            n=cname(node.func); w=any(x&handlers(n) for x in s.t); fn=s.fn[-1] if s.fn else "<module>"
            calls.append((n,node.lineno,fn,w))
            if is_io(node):
                sites.append((node.lineno,n,fn,w))
        def visit_Call(s,n): s._rec(n); s.generic_visit(n)
    V().visit(tree)
    def fn_safe(fn,seen=()):
        cs=[c for c in calls if c[0]==fn]
        if not cs or fn in seen: return False,[]
        chain=[]
        for _,ln,caller,w in cs:
            if w: chain.append(f"{caller}:{ln} wrapped")
            else:
                ok,sub=fn_safe(caller,seen+(fn,))
                if not ok: return False,[f"{caller}:{ln} NOT wrapped"]
                chain.append(f"{caller}:{ln} -> "+"; ".join(sub))
        return True,chain
    bad=0
    for ln,n,fn,w in sites:
        if w: v="direct"
        else:
            ok,ch=fn_safe(fn); v=("CHAIN  "+" | ".join(ch)) if ok else "UNCOVERED"
            bad+= (not ok)
        print(f"{path.split('/')[-1]}:{ln:<4} {n:<9} in {fn:<14} {v}")
    print(f"{path}: {len(sites)} I/O sites, {bad} uncovered\n")
    return bad
if __name__ == "__main__":
    failed = 0
    for p in sys.argv[1:]:
        failed += bool(analyse(p))
    sys.exit(1 if failed else 0)
