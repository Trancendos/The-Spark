from dataclasses import dataclass
from pathlib import Path


@dataclass
class ScanFinding:
    source: str
    category: str
    title: str
    severity: str
    fingerprint: str
    evidence: str = ""
    confidence: float = 0.8
    # Identity of "the same problem" regardless of where in the file it sits; lets the store follow a
    # finding that moved. line is where it was last seen. anchor_kind says how stable the fingerprint is.
    base_key: str = ""
    line: int | None = None
    anchor_kind: str = "none"


class Scanner:
    name = "base"

    def available(self) -> bool:
        raise NotImplementedError

    def scan(self, target: Path) -> list[ScanFinding]:
        raise NotImplementedError
