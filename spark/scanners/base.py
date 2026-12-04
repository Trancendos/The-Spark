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


class Scanner:
    name = "base"

    def available(self) -> bool:
        raise NotImplementedError

    def scan(self, target: Path) -> list[ScanFinding]:
        raise NotImplementedError
