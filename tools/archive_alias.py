"""TOOL-ARCHALIAS-001: move an alias to archived_aliases (never deletes). Exit 0 ok, 2 on I/O or data error."""
import argparse
import datetime
import json
import os
import sys
import tempfile


def archive_alias(path, canonical, reason):
    """Return the number of aliases archived. Raises OSError / ValueError on bad input."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not isinstance(data.get("aliases"), list):
        raise ValueError("%s: missing 'aliases' list" % path)
    moved = [a for a in data["aliases"] if a.get("canonical") == canonical]
    if not moved:
        return 0
    data["aliases"] = [a for a in data["aliases"] if a.get("canonical") != canonical]
    stamp = datetime.date.today().isoformat()
    data.setdefault("archived_aliases", []).extend(
        dict(a, archived=stamp, reason=reason) for a in moved)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return len(moved)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--canonical", required=True)
    ap.add_argument("--reason", required=True)
    args = ap.parse_args(argv)
    try:
        n = archive_alias(args.file, args.canonical, args.reason)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("archived %d alias(es)" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
