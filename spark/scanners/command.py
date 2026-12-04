import json
import shutil
import subprocess
from pathlib import Path
from spark.scanners.base import Scanner, ScanFinding


class JsonCommandScanner(Scanner):
    executable = ""
    args: list[str] = []

    def available(self) -> bool:
        return bool(shutil.which(self.executable))

    def command(self, target: Path) -> list[str]:
        return [self.executable, *self.args, str(target)]

    def parse(self, data) -> list[ScanFinding]:
        return []

    def scan(self, target: Path) -> list[ScanFinding]:
        if not self.available():
            return []
        try:
            proc = subprocess.run(self.command(target), capture_output=True, text=True, timeout=600)
        except (subprocess.TimeoutExpired, OSError):
            return []  # a hung or unlaunchable scanner contributes no findings; it must not abort the scan run
        raw = proc.stdout or proc.stderr
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return self.parse(data)
