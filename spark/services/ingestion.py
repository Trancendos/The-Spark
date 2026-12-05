import hashlib
import json
from dataclasses import dataclass
from typing import Any

from spark.scanners.base import ScanFinding


SEVERITY_MAP = {"error": "high", "warning": "medium", "note": "low", "none": "info"}


def _fingerprint(*parts: str) -> str:
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


def _norm(text: str) -> str:
    return " ".join(str(text).split())


def _artifact_uri(run: dict[str, Any], artifact_location: dict[str, Any]) -> str:
    uri = artifact_location.get("uri")
    if not uri and isinstance(artifact_location.get("index"), int):
        artifacts = run.get("artifacts") or []
        index = artifact_location["index"]
        if 0 <= index < len(artifacts):
            uri = (artifacts[index].get("location") or {}).get("uri")
    return str(uri or "")


def _anchor(result: dict[str, Any], region: dict[str, Any]) -> tuple[str, str]:
    """Pick the most drift-resistant identity for where a finding is, best first.

    1. A fingerprint the scanner itself computed (SARIF partialFingerprints / fingerprints). Scanners derive
       these from code content, so they survive edits elsewhere in the file.
    2. The normalised source snippet. Same code, same identity, whatever line it moved to.
    3. The start line and column. Not drift-resistant, so the store also matches these by proximity.
    4. Nothing (a file-level or location-less result).
    Returns (kind, value).
    """
    for key in ("partialFingerprints", "fingerprints"):
        values = result.get(key)
        if isinstance(values, dict) and values:
            name = sorted(values)[0]
            return "scanner", f"{name}={values[name]}"
    snippet = (region.get("snippet") or {}).get("text") or ((result.get("locations") or [{}])[0].get("physicalLocation", {}).get("contextRegion", {}).get("snippet", {}).get("text"))
    if snippet and _norm(snippet):
        return "snippet", _norm(snippet)
    if region.get("startLine") is not None:
        return "line", f"{region.get('startLine')}:{region.get('startColumn', 0)}"
    return "none", ""


class MalformedSarif(ValueError):
    """The document is not structurally valid SARIF or CycloneDX. The message says where, never echoes content."""


def _obj(value: Any, where: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise MalformedSarif(f"{where} must be an object")
    return value


def _seq(value: Any, where: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise MalformedSarif(f"{where} must be an array")
    return value


def parse_sarif(document: dict[str, Any]) -> list[ScanFinding]:
    findings: list[ScanFinding] = []
    seen: dict[str, int] = {}
    for r_index, run in enumerate(_seq(_obj(document, "document").get("runs"), "runs")):
        run = _obj(run, f"runs[{r_index}]")
        tool = str(_obj(_obj(run.get("tool"), "tool").get("driver"), "tool.driver").get("name", "sarif"))
        for res_index, result in enumerate(_seq(run.get("results"), f"runs[{r_index}].results")):
            where = f"runs[{r_index}].results[{res_index}]"
            result = _obj(result, where)
            rule = str(result.get("ruleId", "unknown"))
            level = str(result.get("level", "warning")).lower()
            msg = str(_obj(result.get("message"), f"{where}.message").get("text", rule))
            loc = ""
            region: dict[str, Any] = {}
            locations = _seq(result.get("locations"), f"{where}.locations")
            if locations:
                phys = _obj(_obj(locations[0], f"{where}.locations[0]").get("physicalLocation"), f"{where}.physicalLocation")
                loc = _artifact_uri(run, _obj(phys.get("artifactLocation"), f"{where}.artifactLocation"))
                region = _obj(phys.get("region"), f"{where}.region")
            kind, anchor = _anchor(result, region)
            base_key = _fingerprint(tool, rule, loc, _norm(msg))
            fingerprint = _fingerprint(base_key, kind, anchor)
            # Two genuinely separate results with identical identity in one document must both survive.
            # Counting in document order keeps the suffix stable when the same document is ingested again.
            occurrence = seen.get(fingerprint, 0)
            seen[fingerprint] = occurrence + 1
            if occurrence:
                fingerprint = _fingerprint(fingerprint, f"#{occurrence}")
            start_line = region.get("startLine")
            findings.append(ScanFinding(
                source=tool, category="sarif", title=msg[:255], severity=SEVERITY_MAP.get(level, "medium"),
                fingerprint=fingerprint, evidence=json.dumps(result, sort_keys=True), confidence=0.85,
                base_key=base_key, line=start_line if isinstance(start_line, int) else None, anchor_kind=kind,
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
    for index, item in enumerate(_seq(_obj(document, "document").get("components"), "components")):
        where = f"components[{index}]"
        item = _obj(item, where)
        licenses: list[str] = []
        for entry in _seq(item.get("licenses"), f"{where}.licenses"):
            lic = _obj(entry, f"{where}.licenses[]").get("license") or {}
            lic = _obj(lic, f"{where}.licenses[].license")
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
