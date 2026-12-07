"""FN-FLEET-ERRCODE-001 - stable error codes, a support-level ladder, and generated knowledge-base articles.

Standard library only, so it can be vendored into any worker. It NEVER executes a repair: it
decides which support tier an error belongs at and what the next step is, and says whether a
step may run automatically under the caller's autonomy level. Running a step is the caller's job.

Why a new scheme: an earlier prototype (archived, not in this repository) built codes from a
timestamp, so the same error got a different code every time and occurrences could not be
counted. Here the code depends only on the category and the *shape* of the message (numbers,
ids, paths and quoted values are removed first), so ``database is locked`` is one code.

Support tiers (the ladder an error climbs when a lower tier did not fix it):
  L0  the platform repairs itself (automatic, only for steps marked safe)
  L1  the user fixes it from a plain-language article, no coding needed
  L2  an AI assistant guides the user step by step
  L3  a human support person
  L4  engineering
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field

TIERS = ("L0", "L1", "L2", "L3", "L4")
TIER_NAMES = {
    "L0": "The platform repairs itself",
    "L1": "You can fix this yourself",
    "L2": "Ask the AI assistant to guide you",
    "L3": "Contact human support",
    "L4": "Engineering",
}
AUTONOMY_LEVELS = ("observe", "propose", "constrained_execute", "approved_execute")  # mirrors spark.services.turings_hub
_AUTO_OK = ("constrained_execute", "approved_execute")
_NORMALISE = (
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<id>"),
    (re.compile(r"'[^']*'|\"[^\"]*\""), "<str>"),
    (re.compile(r"(?:[A-Za-z]:)?(?:[\\/][\w.\-]+){2,}"), "<path>"),
    (re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{8,}\b", re.I), "<hex>"),
    (re.compile(r"\b\d+(?:\.\d+)*\b"), "<n>"),
)


class ErrorCodeError(Exception):
    """A playbook file cannot be read, is malformed, or an output cannot be written."""


def shape(message: str) -> str:
    """The message with its variable parts replaced, so equal errors have equal shapes."""
    text = str(message)
    for pattern, token in _NORMALISE:
        text = pattern.sub(token, text)
    return " ".join(text.lower().split())


def error_code(category: str, message: str) -> str:
    """Stable code ``ERR-<CATEGORY>-<8 hex>``: same category and message shape, same code."""
    full = re.sub(r"[^A-Z]", "", str(category).upper()) or "GENERAL"
    digest = hashlib.sha256(f"{full}|{shape(message)}".encode("utf-8")).hexdigest()[:8].upper()
    return f"ERR-{full[:12]}-{digest}"  # the hash sees the whole category; only the label is shortened


@dataclass(frozen=True)
class Step:
    action: str
    safe_to_automate: bool = False


@dataclass(frozen=True)
class Playbook:
    id: str
    category: str
    pattern: re.Pattern[str]
    title: str
    summary: str  # plain language, no jargon
    example: str  # a realistic message this playbook matches; the article's code is computed from it
    tiers: dict[str, tuple[Step, ...]]


@dataclass(frozen=True)
class Plan:
    code: str
    playbook_id: str
    tier: str
    tier_name: str
    mode: str  # automatic | propose | guide | handoff
    steps: tuple[str, ...]
    escalates_to: str | None
    matched: bool


def _text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ErrorCodeError(f"{what} must be a non-empty string")
    return value


def parse_playbooks(data: object) -> tuple[list[Playbook], str | None]:
    """Validate and build playbooks from decoded JSON. Returns (playbooks, support_contact)."""
    if not isinstance(data, dict) or not isinstance(data.get("playbooks"), list) or not data["playbooks"]:
        raise ErrorCodeError("playbook file needs a non-empty 'playbooks' list")
    contact = data.get("meta", {}).get("support_contact") if isinstance(data.get("meta"), dict) else None
    books: list[Playbook] = []
    seen: set[str] = set()
    for raw in data["playbooks"]:
        if not isinstance(raw, dict):
            raise ErrorCodeError("each playbook must be an object")
        pid = _text(raw.get("id"), "playbook id")
        if pid in seen:
            raise ErrorCodeError(f"duplicate playbook id: {pid}")
        if pid.lower() == "readme":
            raise ErrorCodeError("playbook id 'README' is reserved: it would overwrite the generated index")
        seen.add(pid)
        try:
            pattern = re.compile(_text(raw.get("match"), f"{pid}: match"), re.I)
        except re.error as exc:
            raise ErrorCodeError(f"{pid}: invalid match pattern: {exc}") from None
        example = _text(raw.get("example"), f"{pid}: example")
        if not pattern.search(example):
            raise ErrorCodeError(f"{pid}: example does not match the playbook's own pattern")
        raw_tiers = raw.get("tiers")
        if not isinstance(raw_tiers, dict) or not raw_tiers:
            raise ErrorCodeError(f"{pid}: tiers must be a non-empty object")
        tiers: dict[str, tuple[Step, ...]] = {}
        for tier in sorted(raw_tiers, key=lambda t: TIERS.index(t) if t in TIERS else 99):
            if tier not in TIERS:
                raise ErrorCodeError(f"{pid}: unknown tier {tier!r}")
            steps_raw = raw_tiers[tier]
            if not isinstance(steps_raw, list) or not steps_raw:
                raise ErrorCodeError(f"{pid}: tier {tier} needs at least one step")
            steps = []
            for s in steps_raw:
                if not isinstance(s, dict) or not isinstance(s.get("safe_to_automate", False), bool):
                    raise ErrorCodeError(f"{pid}: tier {tier} step must be an object with a boolean safe_to_automate")
                if s.get("safe_to_automate") and tier != "L0":
                    raise ErrorCodeError(f"{pid}: only L0 steps can be automatic")
                steps.append(Step(_text(s.get("action"), f"{pid}: {tier} action"), bool(s.get("safe_to_automate", False))))
            tiers[tier] = tuple(steps)
        books.append(Playbook(pid, re.sub(r"[^A-Z]", "", _text(raw.get("category"), f"{pid}: category").upper()) or "GENERAL",
                              pattern, _text(raw.get("title"), f"{pid}: title"), _text(raw.get("summary"), f"{pid}: summary"), example, tiers))
    return books, contact if isinstance(contact, str) and contact.strip() else None


def _read(path: str) -> str | None:
    try:
        with open(path, "rb") as fh:
            return fh.read(2_000_000).decode("utf-8", "replace")
    except OSError:
        return None


def load_playbooks(path: str) -> tuple[list[Playbook], str | None]:
    text = _read(path)
    if text is None:
        raise ErrorCodeError(f"cannot read playbooks: {path}")
    try:
        data = json.loads(text)
    except ValueError:
        raise ErrorCodeError("playbook file is not valid JSON") from None
    return parse_playbooks(data)


GENERIC = Playbook(
    "generic", "GENERAL", re.compile(r"."), "Something went wrong",
    "This error has no specific guide yet. Note the error code and contact support: it is how the team recognises the same problem again.",
    "unknown error",
    {"L1": (Step("Try the action once more after a short wait."),), "L3": (Step("Contact support and quote the error code."),),
     "L4": (Step("Engineering: add a playbook for this code."),)},
)


def find_playbook(books: list[Playbook], category: str, message: str) -> Playbook | None:
    """First playbook whose category matches and whose pattern matches the message."""
    cat = re.sub(r"[^A-Z]", "", str(category).upper()) or "GENERAL"
    return next((b for b in books if b.category == cat and b.pattern.search(str(message))), None)


def plan(books: list[Playbook], category: str, message: str, *, attempts: int = 0, autonomy: str = "propose") -> Plan:
    """What to do now. ``attempts`` = how many lower-tier fixes already failed (the error came back).

    The tier climbs one available step of the ladder per failed attempt and stops at the last one.
    L0 is automatic only when the autonomy level allows execution AND every step is marked safe.
    """
    if autonomy not in AUTONOMY_LEVELS:
        raise ValueError(f"autonomy must be one of {AUTONOMY_LEVELS}")
    if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0:
        raise ValueError("attempts must be a non-negative integer")
    book = find_playbook(books, category, message)
    matched = book is not None
    book = book or GENERIC
    available = [t for t in TIERS if t in book.tiers]
    tier = available[min(attempts, len(available) - 1)]
    steps = book.tiers[tier]
    if tier == "L0":
        mode = "automatic" if autonomy in _AUTO_OK and all(s.safe_to_automate for s in steps) else "propose"
    else:
        mode = {"L1": "guide", "L2": "guide"}.get(tier, "handoff")
    nxt = available[available.index(tier) + 1] if available.index(tier) + 1 < len(available) else None
    return Plan(error_code(category, message), book.id, tier, TIER_NAMES[tier], mode, tuple(s.action for s in steps), nxt, matched)


def render_article(book: Playbook, code: str, support_contact: str | None = None) -> str:
    """A plain-language knowledge-base article for one playbook, covering every support level it defines."""
    out = [
        f"# {book.title}",
        "",
        f"**Error code:** `{code}`",
        "",
        "<!-- GENERATED by spark/fleet/error_codes.py from config/error-playbooks.json. Edit the playbook, not this file. -->",
        "",
        book.summary,
        "",
        "Work through the levels in order. Stop as soon as the problem is fixed. If it comes back, move to the next level.",
        "",
    ]
    for tier in TIERS:
        steps = book.tiers.get(tier)
        if not steps:
            continue
        out.append(f"## {tier}: {TIER_NAMES[tier]}")
        out.append("")
        if tier == "L0":
            out.append("The platform tries these on its own where it is allowed to. They are listed so you know what was attempted.")
            out.append("")
        if tier == "L3":
            out.append(f"Support contact: {support_contact or 'your Trancendos administrator (the support channel has not been set yet)'}.")
            out.append("")
        out.extend(f"{i}. {s.action}" + (" *(safe to run automatically)*" if s.safe_to_automate else "") for i, s in enumerate(steps, 1))
        out.append("")
    return "\n".join(out)


def sample_code(book: Playbook) -> str:
    """The code a real error of this kind gets at runtime: computed from the playbook's example message."""
    return error_code(book.category, book.example)


def write_articles(books: list[Playbook], out_dir: str, support_contact: str | None = None) -> list[str]:
    """Write one article per playbook plus an index. Returns the file names written."""
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as exc:
        raise ErrorCodeError(f"cannot create {out_dir}: {type(exc).__name__}") from exc
    written = []
    index = ["# Knowledge base: error guides", "", "<!-- GENERATED -->", "", "| Guide | Category | Playbook |", "|---|---|---|"]
    for book in books:
        name = f"{book.id}.md"
        try:
            with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
                fh.write(render_article(book, sample_code(book), support_contact))
        except OSError as exc:
            raise ErrorCodeError(f"cannot write {name}: {type(exc).__name__}") from exc
        written.append(name)
        index.append(f"| [{book.title}]({name}) | {book.category} | `{book.id}` |")
    try:
        with open(os.path.join(out_dir, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(index) + "\n")
    except OSError as exc:
        raise ErrorCodeError(f"cannot write README.md: {type(exc).__name__}") from exc
    return written


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    ap = argparse.ArgumentParser(description="Generate knowledge-base articles from error playbooks")
    ap.add_argument("--playbooks", required=True)
    ap.add_argument("--kb-dir", required=True)
    args = ap.parse_args(argv)
    try:
        books, contact = load_playbooks(args.playbooks)
        names = write_articles(books, args.kb_dir, contact)
    except ErrorCodeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{len(names)} articles written to {args.kb_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
