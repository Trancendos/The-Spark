from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import shlex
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
    # No shell: commands come from the static table in spark.services.ecosystems and contain no shell
    # operators, so they are tokenised and executed directly (no injection surface, no shell expansion).
    try:
        proc = subprocess.run(shlex.split(command), cwd=path, shell=False, capture_output=True, text=True, timeout=timeout)  # noqa: S603 - static argv from ecosystems table, no shell
    except subprocess.TimeoutExpired:
        return ValidationResult(name, command, False, 124, f"timed out after {timeout}s")
    except ValueError as exc:  # shlex.split: unbalanced quotes
        return ValidationResult(name, command, False, 2, f"cannot parse command: {exc}")
    except OSError as exc:
        return ValidationResult(name, command, False, 127, f"cannot execute {shlex.split(command)[0]!r}: {type(exc).__name__}")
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
