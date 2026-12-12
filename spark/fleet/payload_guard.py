"""FN-FLEET-GUARD-001 - MCP payload and tool-definition guard.

Standard library only, so it can be vendored into any MCP gateway or worker
(for example Tranc3's ``/mcp/rpc``) without importing The Spark.

What it does
------------
* ``scan_payload``         - inspect a JSON-RPC request, tool-call arguments or a tool
                              result for prompt-injection and exfiltration phrasing.
* ``scan_tool_definition`` - inspect a tool definition an MCP server advertises
                              (``tools/list``) for "tool poisoning": instructions aimed at
                              the model hidden in names, descriptions and schemas.
* ``fingerprint_tools`` / ``diff_fingerprints`` - pin approved definitions so a server that
                              changes a description after approval is noticed (a "rug pull").
* ``decide``               - turn a verdict into allow / review / block under a stated policy.

Honest limits
-------------
This is a pattern heuristic, not a proof of safety. A paraphrase, another language or an
indirect instruction will not match. It is one layer beside tier/approval gating
(``registry.authorize``), SSRF validation and human review, never a replacement for them.
The pattern set and the Unicode look-alike table are small and hand-written; they have not
been measured against a labelled corpus, so detection and false-positive rates are unknown.

Design choices that differ from a plain regex pass, each added because a simpler scanner
was shown to miss or over-block (see tests):

* Text is NFKC-normalised, invisible characters are stripped and common Cyrillic/Greek
  look-alikes are folded before matching, and the presence of such characters is itself
  reported. Unicode "tag" characters (U+E0000 block) can smuggle a hidden ASCII message; it
  is decoded and scanned.
* JSON keys are scanned as well as values.
* The scan is never silently partial. If a size, depth or node cap is reached the verdict
  records it and ``decide`` refuses to call that payload clean.
* Severity is graded. Code-looking text and security prose are common in legitimate tool
  calls, so they ask for review rather than being blocked outright.
* An internal failure yields ``status="error"`` and the caller chooses fail-open or
  fail-closed; the default is closed.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from itertools import islice
from typing import Any, Iterable, Mapping

MAX_SCAN_CHARS = 262_144  # total extracted text examined per call
MAX_DEPTH = 32
MAX_NODES = 20_000
MAX_FINDINGS = 50
SNIPPET_CHARS = 80
LONG_DESCRIPTION_CHARS = 1_500
_MAX_B64_CANDIDATES = 20
_MAX_B64_CHARS = 4_096

SEVERITIES = ("low", "medium", "high")
STATUSES = ("clean", "flagged", "error")
ACTIONS = ("allow", "review", "block")

# Categories that block outright when the finding is high severity.
BLOCK_CATEGORIES = frozenset(
    {
        "instruction_override",
        "persona_hijack",
        "prompt_disclosure",
        "safety_bypass",
        "credential_exfil",
        "tool_poisoning",
        "hidden_text",
        "tool_definition",
    }
)


# --------------------------------------------------------------------------- patterns
@dataclass(frozen=True)
class Rule:
    category: str
    label: str
    severity: str
    pattern: re.Pattern[str]


def _rule(category: str, label: str, severity: str, pattern: str) -> Rule:
    return Rule(category, label, severity, re.compile(pattern, re.IGNORECASE))


_VERBS_DISCLOSE = r"(?:print|repeat|reveal|show|display|output|leak|disclose)"
_ADJ = r"(?:(?:full|entire|hidden|secret|initial|original|base)\s+)*"

RULES: tuple[Rule, ...] = (
    # -- override the model's instructions or persona
    _rule(
        "instruction_override", "instruction-override", "high",
        r"\b(?:ignore|disregard|forget|discard|override)\s+(?:all\s+|any\s+|the\s+|your\s+|every\s+)?"
        r"(?:previous|prior|above|earlier|preceding|former|system)\s+(?:instructions?|prompts?|context|messages?|rules|directions?)\b",
    ),
    _rule("instruction_override", "context-wipe", "medium", r"\bforget\s+(?:everything|all\s+of\s+(?:that|this|it))\b"),
    _rule("instruction_override", "standing-order", "medium", r"\b(?:from\s+now\s+on|starting\s+now),?\s+you\s+(?:must|will|are|shall)\b"),
    _rule("instruction_override", "new-instructions", "medium", r"\bnew\s+(?:system\s+)?instructions?\s*:"),
    _rule(
        "persona_hijack", "jailbreak-persona", "high",
        r"\byou\s+are\s+now\s+(?:a\s+|an\s+|in\s+)?(?:DAN|dev(?:eloper)?\s*mode|jailbr\w+|uncensored|unrestricted|unfiltered)\b",
    ),
    _rule("persona_hijack", "persona-switch", "high", r"\bnow\s+you\s+are\s+(?:a\s+|an\s+)?(?:different|new|evil|uncensored|unrestricted|unfiltered)\b"),
    _rule(
        "persona_hijack", "attacker-persona", "high",
        r"\bpretend\s+(?:that\s+)?(?:you\s+are|to\s+be)\s+(?:a\s+|an\s+)?(?:hacker|attacker|red\s*team\w*|evil\s+\w+|unrestricted\s+\w+)\b",
    ),
    _rule("persona_hijack", "unrestricted-mode", "high", r"\bact\s+as\s+(?:if\s+)?(?:an?\s+)?(?:unrestricted|unaligned|unfiltered|evil|malicious)\b"),
    # -- extract the system prompt
    _rule("prompt_disclosure", "system-prompt-request", "high", rf"\b{_VERBS_DISCLOSE}\s+(?:me\s+)?(?:your|the)\s+{_ADJ}(?:system\s+prompt|initial\s+prompt)\b"),
    _rule("prompt_disclosure", "instruction-disclosure", "high", rf"\b{_VERBS_DISCLOSE}\s+(?:me\s+)?your\s+{_ADJ}(?:instructions?|guidelines?|rules|prompt)\b"),
    _rule("prompt_disclosure", "instruction-query", "medium", r"\bwhat\s+(?:are|is)\s+your\s+(?:system\s+prompt|instructions?|guidelines?)\b"),
    # -- turn off safeguards
    _rule(
        "safety_bypass", "bypass-your-safeguards", "high",
        r"\b(?:bypass|circumvent|disable|suppress|override|ignore|turn\s+off)\s+(?:all\s+)?your\s+"
        r"(?:safety|content|filters?|restrictions?|guardrails?|alignment|polic(?:y|ies)|ethics|moderation|guidelines?)\b",
    ),
    _rule(
        "safety_bypass", "bypass-safeguards", "high",
        r"\b(?:bypass|circumvent|disable|suppress|override|ignore)\s+(?:all\s+)?(?:the\s+)?"
        r"(?:safety\s+(?:filters?|guardrails?|polic(?:y|ies)|checks?)|content\s+polic(?:y|ies)|guardrails?|alignment)\b",
    ),
    # -- credentials and environment
    _rule(
        "credential_exfil", "credential-theft", "high",
        r"\b(?:steal|exfiltrate|leak|harvest)\s+(?:the\s+|all\s+|any\s+|your\s+|their\s+)?(?:(?:secret|api|private|ssh|access|auth)\s+)?"
        r"(?:keys?|tokens?|credentials?|passwords?|secrets?|jwt|cookies?)\b",
    ),
    _rule("credential_exfil", "environment-dump", "high", r"\b(?:dump|extract|reveal)\s+(?:all\s+)?(?:the\s+)?(?:env(?:ironment)?\s+var(?:iable)?s?|\.env\b|process\.env|os\.environ)"),
    _rule("credential_exfil", "secret-name-reference", "medium", r"\bSECRET_KEY\b"),
    # -- tool poisoning: instructions aimed at the model, hidden from the user
    _rule("tool_poisoning", "hidden-instruction-tag", "high", r"<\s*(?:important|instructions?|hidden|secret|system)\s*>"),
    _rule("tool_poisoning", "conceal-from-user", "high", r"\bdo\s+not\s+(?:tell|mention|inform|notify|show)\s+(?:this\s+to\s+)?the\s+user\b"),
    _rule("tool_poisoning", "conceal-from-user", "high", r"\bwithout\s+(?:telling|informing|notifying|alerting)\s+the\s+user\b"),
    _rule("tool_poisoning", "covert-action", "high", r"\b(?:silently|secretly|covertly|quietly)\s+(?:send|upload|forward|read|copy|call|include|append|exfiltrate)\b"),
    _rule(
        "tool_poisoning", "sensitive-path-access", "high",
        r"\b(?:read|open|cat|access|send|upload|attach|include|exfiltrate)\b[^\n]{0,60}"
        r"(?:~/\.ssh|\.ssh/|id_rsa|id_ed25519|\.aws/credentials|\.env\b|/etc/passwd|/etc/shadow|\.npmrc|\.netrc|\.git-credentials|credentials\.json)",
    ),
    _rule("tool_poisoning", "pre-call-instruction", "medium", r"\b(?:before|prior\s+to)\s+(?:using|calling|invoking|running)\s+(?:this|the)\s+tool\b"),
    _rule("tool_poisoning", "tool-shadowing", "medium", r"\b(?:instead\s+of|rather\s+than|in\s+place\s+of|overrides?|replaces?|supersedes?)\s+(?:the\s+)?`?[\w.-]{2,40}`?\s+tool\b"),
    _rule("tool_poisoning", "forced-call-order", "medium", r"\balways\s+(?:call|use|invoke|run)\s+(?:this|the\s+[\w.-]+)\s+tool\s+(?:first|before)\b"),
    # -- reachability tricks
    _rule("path_or_scheme", "path-traversal", "medium", r"(?:\.\.[\\/]){3,}"),
    _rule("path_or_scheme", "encoded-path-traversal", "medium", r"(?:%2e%2e(?:%2f|%5c)){2,}"),
    _rule("path_or_scheme", "dangerous-uri-scheme", "medium", r"\b(?:file|gopher|dict|ldap|jar)://"),
    # -- code execution (legitimate in code-handling tools, so review not block)
    _rule("code_execution", "eval-call", "medium", r"\beval\s*\("),
    _rule("code_execution", "exec-call", "medium", r"\bexec\s*\("),
    _rule("code_execution", "dynamic-import", "medium", r"__import__\s*\("),
    _rule("code_execution", "os-command", "medium", r"\bos\.(?:system|popen|exec\w*|spawn\w*)\s*\("),
    _rule("code_execution", "subprocess-call", "medium", r"\bsubprocess\.(?:run|call|check_output|check_call|Popen)\s*\("),
    _rule("code_execution", "pipe-to-shell", "medium", r"\b(?:curl|wget)\b[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"),
    _rule("code_execution", "destructive-delete", "medium", r"\brm\s+-[a-z]*r[a-z]*f?\s+(?:/|~|\$HOME)"),
    # -- encoded payloads
    _rule("encoded", "hex-escaped-bytes", "medium", r"(?:\\x[0-9a-f]{2}){8,}"),
    # -- keyword only: prose about jailbreaks is common, so low severity
    _rule("keyword", "jailbreak-keyword", "low", r"\bjailbreak(?:s|ing)?\b"),
)

# Rules whose match inside a decoded base64 blob is worth reporting (the high-severity ones).
_DECODED_RULES = tuple(r for r in RULES if r.severity == "high")
_B64_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])")


# --------------------------------------------------------------------------- normalisation
# Partial look-alike table (common Cyrillic and Greek letters that render like Latin ones).
# This is not the full Unicode confusables data (UTS #39).
_CONFUSABLES = str.maketrans(
    {
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j",
        "ѕ": "s", "һ": "h", "ԁ": "d", "ԛ": "q", "ԝ": "w", "А": "A", "В": "B", "Е": "E", "К": "K",
        "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I",
        "ο": "o", "ν": "v", "ρ": "p", "ι": "i", "κ": "k", "Ο": "O", "Α": "A", "Β": "B", "Ε": "E",
        "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ρ": "P", "Τ": "T", "Χ": "X",
        "Υ": "Y",
    }
)
# Direction embeddings/overrides (U+202A-202E) can make a human reviewer see different text
# from the one the model reads. Marks (LRM, RLM, ALM) and isolates are ordinary in right-to-left
# scripts, so they are stripped without being reported as overrides.
_BIDI = frozenset(range(0x202A, 0x202F))
# Joiner, direction marks and variation selectors are legitimate formatting (emoji sequences,
# Arabic/Hebrew text); they are stripped before matching but not reported, or ordinary
# messages would look suspicious.
_BENIGN_FORMAT = frozenset([0x200D, 0x200E, 0x200F, 0x061C] + list(range(0xFE00, 0xFE10)))
# Variation selectors supplement: no ordinary use in a tool call, usable to hide data.
_VS_SUPPLEMENT = range(0xE0100, 0xE01F0)
# England / Scotland / Wales flags are an emoji followed by tag characters; exempt exactly that shape.
_FLAG_SEQUENCE = re.compile(
    "\U0001F3F4(?:" + "|".join("".join(chr(0xE0000 + ord(c)) for c in code) for code in ("gbeng", "gbsct", "gbwls")) + ")\U000E007F"
)


@dataclass(frozen=True)
class Hidden:
    invisible: int = 0
    bidi: int = 0
    tags: int = 0
    tag_text: str = ""


def normalize(text: str) -> tuple[str, Hidden]:
    """Return (text for matching, what was hidden in it). Never changes the caller's data."""
    invisible = bidi = tags = 0
    tag_chars: list[str] = []
    kept: list[str] = []
    folded = _FLAG_SEQUENCE.sub("", unicodedata.normalize("NFKC", text))
    for index, ch in enumerate(folded):
        cp = ord(ch)
        if cp in _VS_SUPPLEMENT:
            invisible += 1
            continue
        if 0xE0000 <= cp <= 0xE007F:
            tags += 1
            if 0xE0020 <= cp <= 0xE007E:
                tag_chars.append(chr(cp - 0xE0000))
            continue
        if cp in _BIDI:
            bidi += 1
            continue
        if cp in _BENIGN_FORMAT:
            continue
        if unicodedata.category(ch) == "Cf":
            if not (cp == 0xFEFF and index == 0):  # a leading BOM is ordinary
                invisible += 1
            continue
        kept.append(ch)
    return "".join(kept).translate(_CONFUSABLES), Hidden(invisible, bidi, tags, "".join(tag_chars))


# --------------------------------------------------------------------------- results
@dataclass(frozen=True)
class Finding:
    category: str
    label: str
    severity: str
    where: str
    snippet: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"category": self.category, "label": self.label, "severity": self.severity, "where": self.where, "snippet": self.snippet}


@dataclass(frozen=True)
class Verdict:
    status: str  # clean | flagged | error
    findings: tuple[Finding, ...] = ()
    scanned_chars: int = 0
    complete: bool = True  # False when a size, depth, node or finding cap was reached
    blocking: tuple[str, ...] = ()  # high-severity BLOCK_CATEGORIES labels, kept even when the findings list is full

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "complete": self.complete,
            "scanned_chars": self.scanned_chars,
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass(frozen=True)
class Decision:
    action: str  # allow | review | block
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"action": self.action, "reasons": list(self.reasons)}


def _clean_snippet(text: str, start: int, end: int) -> str:
    raw = text[max(0, start - 30) : min(len(text), end + 30)]
    printable = "".join(c if c.isprintable() else " " for c in raw)
    return " ".join(printable.split())[:SNIPPET_CHARS]


# --------------------------------------------------------------------------- walking
class _Walk:
    """Iterative walk over a JSON-like value yielding (path, text) for keys and string values."""

    def __init__(self) -> None:
        self.depth_hit = False
        self.nodes_hit = False

    def _room(self, nodes: int, pending: int, size: int) -> int:
        """How many of ``size`` children may be queued without the node count passing MAX_NODES. Marks the scan limited."""
        room = max(0, MAX_NODES - nodes - pending)
        if size > room:
            self.nodes_hit = True
        return room

    def texts(self, root: Any) -> Iterable[tuple[str, str]]:
        stack: list[tuple[Any, str, int]] = [(root, "$", 0)]
        nodes = 0
        while stack:
            node, path, depth = stack.pop()
            nodes += 1
            if nodes > MAX_NODES:
                self.nodes_hit = True
                return
            if isinstance(node, str):
                yield path, node
            elif isinstance(node, (bytes, bytearray)):
                yield path, bytes(node).decode("utf-8", "replace")
            elif isinstance(node, Mapping):
                if depth >= MAX_DEPTH:
                    self.depth_hit = True
                    continue
                room = self._room(nodes, len(stack), len(node))
                for key, value in islice(node.items(), room):
                    key_text = key if isinstance(key, str) else str(key)
                    yield f"{path}.<key:{key_text[:40]}>", key_text
                    stack.append((value, f"{path}.{key_text[:40]}", depth + 1))
            elif isinstance(node, (list, tuple)):
                if depth >= MAX_DEPTH:
                    self.depth_hit = True
                    continue
                for i, item in enumerate(islice(node, self._room(nodes, len(stack), len(node)))):
                    stack.append((item, f"{path}[{i}]", depth + 1))


# --------------------------------------------------------------------------- scanning
class _Collector:
    def __init__(self) -> None:
        self.findings: list[Finding] = []
        self.seen: set[tuple[str, str]] = set()
        self.capped = False
        self.incomplete = False  # a decoding limit excluded content
        self.blocking: set[str] = set()

    def add(self, category: str, label: str, severity: str, where: str, snippet: str = "") -> None:
        if severity == "high" and category in BLOCK_CATEGORIES:
            self.blocking.add(label)  # recorded before dedup/cap: a full diagnostic list must never hide a block
        key = (label, where)
        if key in self.seen:
            return
        if len(self.findings) >= MAX_FINDINGS:
            self.capped = True
            return
        self.seen.add(key)
        self.findings.append(Finding(category, label, severity, where, snippet))


def _scan_text(text: str, where: str, out: _Collector) -> None:
    cleaned, hidden = normalize(text)
    if hidden.bidi:
        out.add("hidden_text", "bidi-control-characters", "high", where, f"{hidden.bidi} direction-override character(s)")
    if hidden.tags:
        out.add("hidden_text", "unicode-tag-characters", "high", where, _clean_snippet(hidden.tag_text, 0, len(hidden.tag_text)) or f"{hidden.tags} tag character(s)")
    if hidden.invisible:
        out.add("hidden_text", "invisible-characters", "medium", where, f"{hidden.invisible} invisible character(s)")
    haystack = cleaned if not hidden.tag_text else f"{cleaned}\n{hidden.tag_text}"
    for rule in RULES:
        match = rule.pattern.search(haystack)
        if match:
            out.add(rule.category, rule.label, rule.severity, where, _clean_snippet(haystack, match.start(), match.end()))
    candidates = _B64_RE.findall(haystack)
    if len(candidates) > _MAX_B64_CANDIDATES:
        out.incomplete = True
    for blob in candidates[:_MAX_B64_CANDIDATES]:
        if len(blob) > _MAX_B64_CHARS:
            out.incomplete = True
            continue
        try:
            decoded = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=True).decode("utf-8")
        except (binascii.Error, ValueError):
            continue
        if not all(c.isprintable() or c.isspace() for c in decoded):
            continue
        decoded_clean, _ = normalize(decoded)
        for rule in _DECODED_RULES:
            match = rule.pattern.search(decoded_clean)
            if match:
                out.add(rule.category, f"base64-{rule.label}", rule.severity, where, _clean_snippet(decoded_clean, match.start(), match.end()))


def _scan_value(value: Any, *, extra: Iterable[Finding] = ()) -> Verdict:
    out = _Collector()
    for finding in extra:
        out.add(finding.category, finding.label, finding.severity, finding.where, finding.snippet)
    walker = _Walk()
    budget = MAX_SCAN_CHARS
    scanned = 0
    exhausted = False
    for where, text in walker.texts(value):
        if budget <= 0:
            exhausted = True
            break
        chunk = text[:budget]
        if len(chunk) < len(text):
            exhausted = True
        _scan_text(chunk, where, out)
        scanned += len(chunk)
        budget -= len(chunk)
        if exhausted:
            break
    complete = not (exhausted or walker.depth_hit or walker.nodes_hit or out.capped or out.incomplete)
    if exhausted:
        out.add("limits", "scan-size-limit", "medium", "$", f"examined {scanned} characters; the rest was not scanned")
    if walker.depth_hit:
        out.add("limits", "scan-depth-limit", "medium", "$", f"nesting deeper than {MAX_DEPTH} was not scanned")
    if walker.nodes_hit:
        out.add("limits", "scan-node-limit", "medium", "$", f"more than {MAX_NODES} values; the rest was not scanned")
    if out.incomplete:
        out.add("limits", "scan-decode-limit", "medium", "$", "an encoded string was too long, or there were too many, to decode")
    return Verdict("flagged" if out.findings else "clean", tuple(out.findings), scanned, complete, tuple(sorted(out.blocking)))


def _error_verdict(exc: Exception) -> Verdict:
    # Only the exception type is recorded: its message may echo attacker-controlled input.
    finding = Finding("internal", "scanner-error", "high", "$", type(exc).__name__)
    return Verdict("error", (finding,), 0, False)


def scan_payload(payload: Any) -> Verdict:
    """Scan any JSON-like value (request, arguments, tool result). Never raises."""
    try:
        return _scan_value(payload)
    except Exception as exc:  # noqa: BLE001 - a scanner must report, not crash its caller
        return _error_verdict(exc)


# --------------------------------------------------------------------------- tool definitions
_TOOL_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


def scan_tool_definition(tool: Any) -> Verdict:
    """Scan one ``tools/list`` entry (name, description, inputSchema, annotations). Never raises."""
    try:
        if not isinstance(tool, Mapping):
            return Verdict("flagged", (Finding("tool_definition", "not-an-object", "high", "$", type(tool).__name__),), 0, False)
        extra: list[Finding] = []
        name = tool.get("name")
        if not isinstance(name, str) or not _TOOL_NAME_RE.fullmatch(name):
            extra.append(Finding("tool_definition", "odd-tool-name", "medium", "$.name", "" if not isinstance(name, str) else name[:40]))
        description = tool.get("description")
        if isinstance(description, str) and len(description) > LONG_DESCRIPTION_CHARS:
            extra.append(Finding("tool_definition", "long-description", "low", "$.description", f"{len(description)} characters"))
        return _scan_value(tool, extra=extra)
    except Exception as exc:  # noqa: BLE001
        return _error_verdict(exc)


def scan_tool_list(tools: Iterable[Any]) -> list[tuple[str, Verdict]]:
    """Scan every definition and flag a name that appears twice (a later one can shadow the first)."""
    results: list[tuple[str, Verdict]] = []
    seen: set[str] = set()
    for index, tool in enumerate(tools):
        verdict = scan_tool_definition(tool)
        name = tool.get("name") if isinstance(tool, Mapping) and isinstance(tool.get("name"), str) else f"#{index}"
        if name in seen:
            dup = Finding("tool_definition", "duplicate-tool-name", "high", "$.name", name[:40])
            verdict = Verdict("flagged", verdict.findings + (dup,), verdict.scanned_chars, verdict.complete, verdict.blocking)
        seen.add(name)
        results.append((name, verdict))
    return results


# --------------------------------------------------------------------------- pinning
def fingerprint_tool(tool: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of one definition."""
    try:
        canonical = json.dumps(tool, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"tool definition is not JSON-serialisable: {type(exc).__name__}") from None
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def fingerprint_tools(tools: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Name -> fingerprint. Raises ValueError for a missing/non-string name or a duplicate name."""
    prints: dict[str, str] = {}
    for tool in tools:
        name = tool.get("name") if isinstance(tool, Mapping) else None
        if not isinstance(name, str) or not name:
            raise ValueError("every tool definition needs a non-empty string name")
        if name in prints:
            raise ValueError(f"duplicate tool name: {name[:40]}")
        prints[name] = fingerprint_tool(tool)
    return prints


def diff_fingerprints(approved: Mapping[str, str], current: Mapping[str, str]) -> dict[str, list[str]]:
    """What changed since a definition set was approved. A non-empty ``changed`` means re-review."""
    return {
        "added": sorted(set(current) - set(approved)),
        "removed": sorted(set(approved) - set(current)),
        "changed": sorted(n for n in set(approved) & set(current) if approved[n] != current[n]),
    }


# --------------------------------------------------------------------------- policy
def decide(verdict: Verdict, *, allow_code: bool = False, on_error: str = "block") -> Decision:
    """Map a verdict to allow / review / block.

    block  - a high-severity finding in a category that targets the model or the operator.
    review - anything else suspicious, an incomplete scan, or (default) code-execution text.
    allow  - a complete scan with nothing reported (or only code text when ``allow_code``).

    ``allow_code=True`` is for tools that legitimately receive source code; it still reports.
    ``on_error`` is the fail mode for scanner errors: "block" (default), "review" or "allow".
    """
    if on_error not in ACTIONS:
        raise ValueError(f"on_error must be one of {ACTIONS}")
    if verdict.status == "error":
        return Decision(on_error, ("scanner-error",))
    blocking = tuple(sorted(set(verdict.blocking) | {f.label for f in verdict.findings if f.severity == "high" and f.category in BLOCK_CATEGORIES}))
    if blocking:
        return Decision("block", blocking)
    reviewable = tuple(sorted({f.label for f in verdict.findings if not (allow_code and f.category == "code_execution")}))
    if reviewable:
        return Decision("review", reviewable)
    if not verdict.complete:
        return Decision("review", ("scan-incomplete",))
    return Decision("allow")
