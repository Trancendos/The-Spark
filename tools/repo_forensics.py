"""TOOL-FORENSICS-001: read-only forensic measurements of one cloned repository.

Measures only what it can count: files and lines by language, top-level directory sizes, tests,
Dockerfiles, CI/workflow files (counted, never run), dependency manifests, licence, README head, and
text mentions of paid-service names (mentions are not proof of use). Never edits, moves or deletes.

    python3 tools/repo_forensics.py --root /path/to/repo --out report.json

Exit 0 ok, 2 on an unreadable root or output path (no partial report is written).
"""
import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter

SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", "target", ".next"}
LANG = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript",
        ".mjs": "JavaScript", ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".cs": "C#",
        ".rb": "Ruby", ".php": "PHP", ".dart": "Dart", ".swift": "Swift", ".sh": "Shell", ".sql": "SQL",
        ".html": "HTML", ".css": "CSS", ".md": "Markdown", ".json": "JSON", ".yml": "YAML", ".yaml": "YAML",
        ".toml": "TOML"}
CODE_LANGS = {"Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "Kotlin", "C#", "Ruby", "PHP", "Dart",
              "Swift", "Shell", "SQL"}
MANIFESTS = {"package.json", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml", "pom.xml",
             "build.gradle", "Gemfile", "composer.json", "pubspec.yaml"}
PAID = re.compile(r"\b(openai|anthropic|stripe|twilio|sendgrid|datadog|sentry|auth0|supabase|firebase|"
                  r"cloudflare|vercel|aws|azure|gcp|heroku|pinecone|algolia)\b", re.I)
MAX_BYTES = 1_500_000


def count_lines(path):
    """Return the number of lines in a text file, or 0 for files larger than MAX_BYTES. Raises OSError."""
    if os.path.getsize(path) > MAX_BYTES:
        return 0
    with open(path, "rb") as fh:
        return sum(1 for _ in fh)


def scan(root):
    """Return the measurement dict for the repo at root. Raises OSError if root cannot be walked."""
    if not os.path.isdir(root):
        raise OSError("not a directory: %s" % root)
    files = Counter()
    lines = Counter()
    top = Counter()
    found = {"tests": 0, "dockerfiles": 0, "ci_files": 0, "manifests": [], "licence": None}
    mentions = Counter()
    skipped = 0
    for dirpath, dirs, names in os.walk(root, onerror=_raise):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(dirpath, root)
        head = "." if rel == "." else rel.split(os.sep)[0]
        for n in names:
            p = os.path.join(dirpath, n)
            ext = os.path.splitext(n)[1].lower()
            lang = LANG.get(ext)
            try:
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
            if re.search(r"(^test_|_test\.|\.test\.|\.spec\.)", low):
                found["tests"] += 1
            if low.startswith("dockerfile") or low == "docker-compose.yml":
                found["dockerfiles"] += 1
            if ".github" in rel.split(os.sep) or ".forgejo" in rel.split(os.sep) or low == ".gitlab-ci.yml":
                found["ci_files"] += 1
            if n in MANIFESTS:
                found["manifests"].append(os.path.relpath(p, root))
            if low.startswith("license") or low.startswith("licence"):
                found["licence"] = n
            if lang in ("Markdown", "JSON", "YAML", "TOML") or n in MANIFESTS:
                try:
                    if os.path.getsize(p) < MAX_BYTES:
                        with open(p, encoding="utf-8", errors="ignore") as fh:
                            for m in PAID.findall(fh.read()):
                                mentions[m.lower()] += 1
                except OSError:
                    skipped += 1
    code_lines = sum(v for k, v in lines.items() if k in CODE_LANGS)
    return {"files_by_language": dict(files), "lines_by_language": dict(lines), "code_lines": code_lines,
            "top_level_code_lines": dict(top.most_common(15)), **found,
            "paid_service_mentions": dict(mentions.most_common(10)), "unreadable_files_skipped": skipped,
            "readme_head": readme_head(root)}


def _raise(err):
    raise err


def readme_head(root):
    """First 500 chars of the README, or None if absent or unreadable (never aborts the scan)."""
    for n in ("README.md", "readme.md", "README"):
        p = os.path.join(root, n)
        try:
            if os.path.isfile(p):
                with open(p, encoding="utf-8", errors="ignore") as fh:
                    return fh.read(500)
        except OSError:
            continue
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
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
