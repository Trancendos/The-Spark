from spark.core.fsutil import safe_exists
import os
import shutil
import subprocess
from pathlib import Path


class GGUFLocalRuntime:
    def __init__(self, model_path: str | None = None, port: int = 8080):
        self.model_path = Path(model_path or os.getenv("IMPFY_GGUF_PATH", "models/impfy.gguf"))
        self.port = port
        self.process: subprocess.Popen | None = None

    def status(self) -> dict:
        executable = shutil.which("llama-server") or shutil.which("llama.cpp-server")
        return {
            "model_path": str(self.model_path),
            "model_present": safe_exists(self.model_path),
            "llama_server": executable,
            "ready_to_launch": bool(executable and safe_exists(self.model_path)),
            "running": bool(self.process and self.process.poll() is None),
        }

    def start(self) -> dict:
        state = self.status()
        if not state["model_present"]:
            raise FileNotFoundError(f"GGUF model not found: {self.model_path}")
        if not state["llama_server"]:
            raise RuntimeError("llama-server executable is not installed or not on PATH")
        if state["running"]:
            return state
        try:
            self.process = subprocess.Popen([
                state["llama_server"], "-m", str(self.model_path), "--host", "127.0.0.1", "--port", str(self.port),
            ])
        except OSError as exc:
            raise RuntimeError(f"could not start llama-server: {type(exc).__name__}") from exc
        return self.status()
