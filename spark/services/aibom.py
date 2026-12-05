from spark.core.fsutil import safe_exists, safe_is_file
import hashlib
from datetime import datetime, UTC
from pathlib import Path
from spark.core.config import settings


def _sha256(path: Path) -> str | None:
    """SHA-256 of the file, or None when it is absent or cannot be read (the BOM then simply carries no hash)."""
    if not safe_exists(path) or not safe_is_file(path):
        return None
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()


def generate_ai_bom(model_path: str | None = None, skills: list[dict] | None = None) -> dict:
    path = Path(model_path or getattr(settings, "impfy_gguf_path", "./models/impfy.gguf"))
    model_hash = _sha256(path)
    components = [{
        "type": "machine-learning-model",
        "bom-ref": "impfy:gguf",
        "name": "Impfy",
        "version": "local",
        "hashes": ([{"alg": "SHA-256", "content": model_hash}] if model_hash else []),
        "properties": [
            {"name": "spark:ai:format", "value": "GGUF"},
            {"name": "spark:ai:path", "value": str(path)},
            {"name": "spark:ai:present", "value": str(safe_exists(path)).lower()},
        ],
    }, {
        "type": "application",
        "bom-ref": "impfy:runtime",
        "name": "llama.cpp compatible runtime",
        "version": "external-local-runtime",
    }]
    for skill in skills or []:
        components.append({
            "type": "application", "bom-ref": f"impfy:skill:{skill.get('id', skill.get('name','unknown'))}",
            "name": skill.get("name", skill.get("id", "Unnamed skill")), "version": str(skill.get("version", "1")),
            "properties": [{"name": "spark:ai:skill-permissions", "value": ",".join(skill.get("permissions", []))}],
        })
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
        "metadata": {"timestamp": datetime.now(UTC).isoformat(), "component": {"type": "application", "name": "The Spark / Impfy"}},
        "components": components,
    }
