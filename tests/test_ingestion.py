from spark.services.ingestion import parse_sarif, parse_cyclonedx, document_hash


def test_sarif_normalization():
    doc = {"runs": [{"tool": {"driver": {"name": "Semgrep"}}, "results": [{"ruleId": "python.lang.test", "level": "error", "message": {"text": "bad pattern"}, "locations": [{"physicalLocation": {"artifactLocation": {"uri": "app.py"}}}]}]}]}
    findings = parse_sarif(doc)
    assert len(findings) == 1
    assert findings[0].source == "Semgrep"
    assert findings[0].severity == "high"
    assert len(findings[0].fingerprint) == 40


def test_cyclonedx_component_normalization_and_hash_stability():
    doc = {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [{"type": "library", "bom-ref": "pkg:npm/a@1", "name": "a", "version": "1", "purl": "pkg:npm/a@1", "licenses": [{"license": {"id": "MIT"}}]}]}
    records = parse_cyclonedx(doc)
    assert records[0].purl == "pkg:npm/a@1"
    assert records[0].licenses == ["MIT"]
    assert document_hash(doc) == document_hash(dict(reversed(list(doc.items()))))
