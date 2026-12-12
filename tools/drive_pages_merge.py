"""TOOL-DRIVEMERGE-001: merge saved Drive search pages ({files:[...]}), dedupe by id.
Exit 0 ok, 2 on unreadable or malformed input (no partial output is written)."""
import argparse
import json
import os
import sys
import tempfile


def merge_pages(paths):
    """Return (files, per_page_new_counts). Raises OSError / ValueError."""
    seen, merged, counts = set(), [], []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        items = data.get("files") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("%s: no 'files' list" % p)
        new = 0
        for f in items:
            if not isinstance(f, dict) or "id" not in f:
                raise ValueError("%s: item without id" % p)
            if f["id"] not in seen:
                seen.add(f["id"])
                merged.append(f)
                new += 1
        counts.append(new)
    return merged, counts


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("pages", nargs="+")
    args = ap.parse_args(argv)
    try:
        merged, counts = merge_pages(args.pages)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(args.out)))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(merged, out)
            os.replace(tmp, args.out)
        except OSError:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("merged %d unique items; new per page: %s" % (len(merged), counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
