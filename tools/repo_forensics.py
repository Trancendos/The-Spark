"""TOOL-FORENSICS-001: read-only forensic measurements of one cloned repository.

Measures only what it can count: files and lines by language, top-level directory sizes, tests,
Dockerfiles, CI/workflow files (counted, never run), dependency manifests, licence, README head, and
text mentions of paid-service names (mentions are not proof of use). Never edits, moves or deletes.

    python3 tools/repo_forensics.py --root /path/to/repo --out report.json

Exit 0 ok, 2 on an unreadable root or an unusable output path (no partial report is written). Unreadable files and subdirectories are skipped and counted.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter

SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", "target", ".next", "vendor"}
LANG = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript",
        ".mjs": "JavaScript", ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".cs": "C#",
        ".rb": "Ruby", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".hpp": "C++", ".php": "PHP", ".dart": "Dart", ".swift": "Swift", ".sh": "Shell", ".sql": "SQL",
        ".html": "HTML", ".css": "CSS", ".md": "Markdown", ".json": "JSON", ".yml": "YAML", ".yaml": "YAML",
        ".toml": "TOML"}
CODE_LANGS = {"Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "Kotlin", "C#", "Ruby", "PHP", "Dart",
              "Swift", "Shell", "SQL", "C", "C++"}
MANIFESTS = {"package.json", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml", "pom.xml",
             "build.gradle", "Gemfile", "composer.json", "pubspec.yaml"}
PAID = re.compile(r"\b(openai|anthropic|stripe|twilio|sendgrid|datadog|sentry|auth0|supabase|firebase|"
                  r"cloudflare|vercel|aws|azure|gcp|heroku|pinecone|algolia)\b", re.I)
MAX_BYTES = 1_500_000


def count_lines(path):
    """Return the number of lines in a regular text file. Callers check size and type first. Raises OSError."""
    with open(path, "rb") as fh:
        return sum(1 for _ in fh)


def scan(root):
    """Return the measurement dict for the repo at root. Raises OSError if root cannot be walked."""
    if not os.path.isdir(root):
        raise OSError("not a directory: %s" % root)
    files = Counter()
    lines = Counter()
    top = Counter()
    found = {"tests": 0, "dockerfiles": 0, "compose_files": 0, "ci_files": 0, "manifests": [], "licence": None,
             "nested_licences": []}
    oversized = []
    symlinks = 0
    mentions = Counter()
    skipped = 0
    def on_walk_error(err):
        nonlocal skipped
        if os.path.abspath(str(err.filename)) == os.path.abspath(root):
            raise err  # an unreadable root is fatal; any deeper directory is skipped and counted
        skipped += 1

    for dirpath, dirs, names in os.walk(root, onerror=on_walk_error):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(dirpath, root)
        head = "." if rel == "." else rel.split(os.sep)[0]
        for n in names:
            p = os.path.join(dirpath, n)
            if os.path.islink(p):
                symlinks += 1  # never follow: a link can point outside the repo or at a device
                continue
            ext = os.path.splitext(n)[1].lower()
            lang = LANG.get(ext)
            try:
                if lang and os.path.getsize(p) > MAX_BYTES:
                    oversized.append(os.path.relpath(p, root))
                    nl = 0
                else:
                    nl = count_lines(p) if lang else 0
            except OSError:
                skipped += 1
                continue
            if lang:
                files[lang] += 1
                lines[lang] += nl
                if lang in CODE_LANGS:
                    top[head] += nl
            low = n.lower()
            if re.search(r"(^test_|_test\.|\.test\.|\.spec\.|tests?\.(java|cs)$)", low):
                found["tests"] += 1
            if low.startswith("dockerfile"):
                found["dockerfiles"] += 1
            if low in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
                found["compose_files"] += 1
            parts = rel.split(os.sep)
            if ("workflows" in parts and any(x in parts for x in (".github", ".forgejo", ".gitea"))) \
                    or low == ".gitlab-ci.yml":
                found["ci_files"] += 1
            if n in MANIFESTS:
                found["manifests"].append(os.path.relpath(p, root))
            if low.startswith("license") or low.startswith("licence"):
                if rel == ".":
                    found["licence"] = n
                else:
                    found["nested_licences"].append(os.path.relpath(p, root))
            if lang in ("Markdown", "JSON", "YAML", "TOML") or n in MANIFESTS:
                try:
                    if os.path.getsize(p) <= MAX_BYTES:
                        with open(p, encoding="utf-8", errors="ignore") as fh:
                            for m in PAID.findall(fh.read()):
                                mentions[m.lower()] += 1
                except OSError:
                    skipped += 1
    code_lines = sum(v for k, v in lines.items() if k in CODE_LANGS)
    readme, readme_failed = readme_head(root)
    skipped += readme_failed
    return {"files_by_language": dict(files), "lines_by_language": dict(lines), "code_lines": code_lines,
            "top_level_code_lines": dict(top.most_common(15)), **found,
            "paid_service_mentions": dict(mentions.most_common(10)), "unreadable_files_skipped": skipped,
            "oversized_files_not_counted": oversized, "symlinks_skipped": symlinks,
            "totals_complete": not oversized and not skipped, "readme_head": readme}


def readme_head(root):
    """Return (first 500 chars of a root-level README or None, count of README read failures)."""
    failed = 0
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return None, 1
    for n in names:
        p = os.path.join(root, n)
        if not re.fullmatch(r"readme(\.\w+)?", n, re.I) or os.path.islink(p):
            continue
        try:
            if os.path.isfile(p):
                with open(p, encoding="utf-8", errors="ignore") as fh:
                    return fh.read(500), failed
        except OSError:
            failed += 1
    return None, failed


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    root_real = os.path.realpath(args.root)
    out_real = os.path.realpath(args.out)
    if out_real == root_real or out_real.startswith(root_real + os.sep):
        print("error: --out must be outside --root (the scan is read-only)", file=sys.stderr)
        return 2
    try:
        rep = scan(args.root)
        rep["root"] = os.path.basename(os.path.abspath(args.root))
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(args.out)))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(rep, out, indent=1)
            os.replace(tmp, args.out)
        except OSError:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("%s: %d code lines" % (rep["root"], rep["code_lines"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
