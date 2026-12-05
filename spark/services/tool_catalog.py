from __future__ import annotations

# Curated adapters only. The Spark deliberately does not auto-install arbitrary AI tools
# from discovery directories; candidates must pass licence, privacy, provenance and cost gates.
TOOL_CATALOG = [
    {"id": "trivy", "class": "scanner", "cost": "oss", "trust": "approved", "use": "vulnerability/config/secret/SBOM"},
    {"id": "osv-scanner", "class": "scanner", "cost": "oss", "trust": "approved", "use": "dependency vulnerability intelligence"},
    {"id": "gitleaks", "class": "scanner", "cost": "oss", "trust": "approved", "use": "secret discovery"},
    {"id": "semgrep-community", "class": "scanner", "cost": "oss", "trust": "approved", "use": "code/policy rules"},
    {"id": "renovate", "class": "dependency", "cost": "oss", "trust": "approved", "use": "dependency discovery and upgrade proposals"},
    {"id": "llama.cpp", "class": "inference", "cost": "oss", "trust": "approved", "use": "local GGUF Impfy runtime"},
    {"id": "syft", "class": "sbom", "cost": "oss", "trust": "candidate", "use": "CycloneDX/SPDX generation"},
    {"id": "grype", "class": "scanner", "cost": "oss", "trust": "candidate", "use": "SBOM/container vulnerability validation"},
    {"id": "ossf-scorecard", "class": "posture", "cost": "oss", "trust": "candidate", "use": "repository software-supply-chain security health signals"},
    {"id": "defectdojo", "class": "interop", "cost": "oss", "trust": "candidate", "use": "optional finding ingestion/export and vulnerability-management interoperability"},
]


def catalog() -> list[dict]:
    return TOOL_CATALOG
