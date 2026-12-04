import shutil
from dataclasses import dataclass


@dataclass(frozen=True)
class ScannerCapability:
    name: str
    executable: str
    purpose: str
    zero_cost: bool = True
    category: str = "scanner"

    @property
    def installed(self) -> bool:
        return bool(shutil.which(self.executable))


SCANNERS = [
    ScannerCapability("Trivy", "trivy", "Vulnerabilities, misconfiguration, secrets, licences and SBOM"),
    ScannerCapability("OSV-Scanner", "osv-scanner", "Open-source dependency vulnerabilities"),
    ScannerCapability("Gitleaks", "gitleaks", "Secrets detection"),
    ScannerCapability("Semgrep", "semgrep", "Static analysis and policy patterns"),
    ScannerCapability("Ruff", "ruff", "Python lint and correctness"),
    ScannerCapability("Syft", "syft", "CycloneDX/SPDX software bill of materials", category="sbom"),
    ScannerCapability("Grype", "grype", "SBOM, filesystem and container vulnerability validation"),
    ScannerCapability("Renovate", "renovate", "Cross-ecosystem dependency discovery and upgrade proposals", category="dependency"),
    ScannerCapability("npm", "npm", "Node.js dependency/build validation", category="build"),
    ScannerCapability("Maven", "mvn", "Maven dependency/build validation", category="build"),
    ScannerCapability("Gradle", "gradle", "Gradle dependency/build validation", category="build"),
]


def capabilities() -> list[dict]:
    return [
        {
            "name": s.name,
            "executable": s.executable,
            "purpose": s.purpose,
            "installed": s.installed,
            "zero_cost": s.zero_cost,
            "category": s.category,
        }
        for s in SCANNERS
    ]
