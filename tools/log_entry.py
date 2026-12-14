"""TOOL-LOGENTRY-001 - append one line to the append-only activity log, with errors reported.

Replaces ad-hoc shell and Python snippets that wrote to logs/ACTIVITY-LOG.md with no error
handling. Append only: it never rewrites or removes existing text (DEC-009, activity logging).

    python tools/log_entry.py --log logs/ACTIVITY-LOG.md --text "what happened"
"""
from __future__ import annotations

import argparse
import sys

MAX_LEN = 4000


def format_entry(text):
    """One log line: single paragraph, trimmed, bounded in length."""
    one_line = " ".join(text.split())
    if not one_line:
        raise ValueError("empty log text")
    if len(one_line) > MAX_LEN:
        raise ValueError("log text longer than %d characters" % MAX_LEN)
    return "\n- " + one_line + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", required=True)
    ap.add_argument("--text", required=True)
    args = ap.parse_args(argv)
    try:
        entry = format_entry(args.text)
    except ValueError as exc:
        print("bad entry: %s" % exc, file=sys.stderr)
        return 2
    try:
        with open(args.log, "a", encoding="utf-8") as fh:
            fh.write(entry)
    except OSError as exc:
        print("cannot append to %s: %s" % (args.log, exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
