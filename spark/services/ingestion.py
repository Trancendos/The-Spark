import hashlib
import json
from dataclasses import dataclass
from typing import Any

from spark.scanners.base import ScanFinding


SEVERITY_MAP = {"error": "high", "warning": "medium", "note": "low", "none": "info"}


def _fingerprint(*parts: str) -> str:
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


def parse_sarif(document: dict[str, Any]) -> list[ScanFinding]:
    findings: list[ScanFinding] = []
    for run in document.get("runs", []):
        tool = run.get("tool", {}).get("driver", {}).get("name", "sarif")
        for result in run.get("results", []):
            rule = str(result.get("ruleId", "unknown"))
            level = str(result.get("level", "warning")).lower()
            msg = result.get("message", {}).get("text", rule)
            loc = ""
            locations = result.get("locations") or []
            if locations:
                phys = locations[0].get("physicalLocation", {})
                loc = str(phys.get("artifactLocation", {}).get("uri", ""))
            findings.append(ScanFinding(
                source=tool, category="sarif", title=msg[:255], severity=SEVERITY_MAP.get(level, "medium"),
                fingerprint=_fingerprint(tool, rule, loc, msg), evidence=json.dumps(result, sort_keys=True), confidence=0.85
            ))
    return findings


@dataclass(frozen=True)
class ComponentRecord:
    bom_ref: str | None
    name: str
    version: str | None
    purl: str | None
    component_type: str
    licenses: list[str]


def parse_cyclonedx(document: dict[str, Any]) -> list[ComponentRecord]:
    records: list[ComponentRecord] = []
    for item in document.get("components", []):
        licenses: list[str] = []
        for entry in item.get("licenses", []) or []:
            lic = entry.get("license", {}) if isinstance(entry, dict) else {}
            value = lic.get("id") or lic.get("name")
            if value:
                licenses.append(str(value))
        records.append(ComponentRecord(
            bom_ref=item.get("bom-ref"), name=str(item.get("name", "unknown")), version=item.get("version"),
            purl=item.get("purl"), component_type=str(item.get("type", "library")), licenses=licenses
        ))
    return records


def document_hash(document: dict[str, Any]) -> str:
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()
