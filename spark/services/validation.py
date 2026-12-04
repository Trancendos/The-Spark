from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import subprocess

from spark.services.ecosystems import detect_ecosystems


@dataclass
class ValidationResult:
    name: str
    command: str
    passed: bool
    returncode: int
    output: str


def run_command(path: Path, name: str, command: str, timeout: int = 900) -> ValidationResult:
    proc = subprocess.run(command, cwd=path, shell=True, capture_output=True, text=True, timeout=timeout)
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    return ValidationResult(name, command, proc.returncode == 0, proc.returncode, combined[-12000:])


def validation_plan(path: str | Path) -> list[dict]:
    plans = []
    for signal in detect_ecosystems(path):
        for phase in ("build_command", "test_command"):
            command = signal.get(phase)
            if command:
                plans.append({
                    "ecosystem": signal["ecosystem"],
                    "manager": signal["manager"],
                    "phase": phase.replace("_command", ""),
                    "command": command,
                })
    return plans


def execute_validation(path: str | Path) -> dict:
    root = Path(path)
    results = [run_command(root, item["phase"], item["command"]) for item in validation_plan(root)]
    return {
        "passed": bool(results) and all(r.passed for r in results),
        "results": [asdict(r) for r in results],
    }
