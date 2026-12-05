from __future__ import annotations

from spark.core.fsutil import safe_exists
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import shutil
from typing import Literal

Stage = Literal[
    "identity", "geometry", "rigging", "speech_in", "reasoning",
    "speech_out", "facial_animation", "rendering", "governance"
]

@dataclass(frozen=True)
class ToolOption:
    id: str
    stage: Stage
    purpose: str
    license: str
    zero_cost: bool
    local: bool
    status: str
    notes: str = ""


def cornelius_reference(project_root: Path | None = None) -> dict:
    root = project_root or Path(__file__).resolve().parents[2]
    path = root / "assets" / "cornelius" / "reference.png"
    exists = safe_exists(path)
    digest = None
    if exists:
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            digest = None  # present but unreadable: reported without a hash rather than failing the request
    return {
        "name": "Cornelius MacIntyre",
        "kind": "stylised_digital_human",
        "reference_path": str(path),
        "present": exists,
        "sha256": digest,
        "source": "user_provided_reference",
    }


def catalog() -> list[ToolOption]:
    return [
        ToolOption("trellis2", "geometry", "Image-to-3D reconstruction / GLB generation", "MIT-code/model-specific", True, True, "candidate", "High GPU demand; verify model terms before distribution."),
        ToolOption("stable-fast-3d", "geometry", "Fast single-image mesh reconstruction", "Stability community terms", True, True, "candidate", "Zero-price use may still have licence constraints."),
        ToolOption("blender", "rigging", "Mesh cleanup, UVs, shape keys, Rigify armature", "GPL", True, True, "preferred"),
        ToolOption("vrm", "rigging", "Portable humanoid avatar interchange profile", "open_spec", True, True, "preferred"),
        ToolOption("whisper.cpp", "speech_in", "Offline speech recognition and VAD", "MIT", True, True, "preferred"),
        ToolOption("kokoro", "speech_out", "Compact local TTS, including browser-capable ONNX paths", "Apache-2.0", True, True, "preferred"),
        ToolOption("openvoice", "speech_out", "Optional local voice cloning / tone-colour transfer", "MIT", True, True, "optional", "Use only with an authorised voice reference."),
        ToolOption("audio2face-3d", "facial_animation", "Audio-driven facial blendshape / mesh animation", "MIT-SDK", True, True, "preferred", "GPU acceleration recommended."),
        ToolOption("musetalk", "facial_animation", "Real-time 2D talking-face/lip-sync fallback", "project-specific", True, True, "fallback", "Useful before a full rig exists."),
        ToolOption("liveportrait", "facial_animation", "Portrait animation and expression retargeting", "project-specific", True, True, "fallback"),
        ToolOption("three-vrm", "rendering", "WebGL/Three.js VRM rendering", "MIT", True, True, "preferred"),
        ToolOption("talkinghead", "rendering", "Three.js full-body avatar + real-time lip-sync reference runtime", "open_source", True, True, "reference"),
        ToolOption("llama.cpp", "reasoning", "Local GGUF inference for Cornelius/Impfy cognition", "MIT", True, True, "preferred"),
    ]


def runtime_capabilities() -> dict:
    binaries = {
        "blender": shutil.which("blender"),
        "ffmpeg": shutil.which("ffmpeg"),
        "whisper-cli": shutil.which("whisper-cli"),
        "llama-server": shutil.which("llama-server"),
        "python": shutil.which("python") or shutil.which("python3"),
        "node": shutil.which("node"),
    }
    return {"binaries": binaries, "ready_count": sum(bool(v) for v in binaries.values())}


def build_plan(hardware: str = "balanced", target: str = "web") -> dict:
    if hardware not in {"cpu", "balanced", "gpu"}:
        raise ValueError("hardware must be cpu, balanced or gpu")
    geometry = "trellis2" if hardware == "gpu" else "stable-fast-3d"
    face = "audio2face-3d" if hardware == "gpu" else "three-vrm-visemes"
    fallback = "liveportrait" if hardware != "cpu" else "rhubarb-visemes"
    stages = [
        {"stage": "identity", "action": "preserve reference + provenance hash", "deterministic_gate": True},
        {"stage": "geometry", "tool": geometry, "action": "generate candidate 3D asset; never overwrite approved asset"},
        {"stage": "rigging", "tool": "blender+rigify+vrm", "action": "cleanup topology, humanoid rig, ARKit/viseme shape keys"},
        {"stage": "speech_in", "tool": "whisper.cpp", "action": "offline microphone transcription + confidence"},
        {"stage": "reasoning", "tool": "llama.cpp", "action": "Cornelius persona routed through local GGUF with tool permissions"},
        {"stage": "speech_out", "tool": "kokoro", "action": "local TTS; OpenVoice only for authorised voice cloning"},
        {"stage": "facial_animation", "tool": face, "fallback": fallback, "action": "map audio/phonemes to visemes, expressions and head motion"},
        {"stage": "rendering", "tool": "three-vrm" if target == "web" else "godot-or-blender", "action": "real-time interactive avatar runtime"},
        {"stage": "governance", "action": "asset/model/voice provenance, consent, licence, hash, capability and safety gates", "deterministic_gate": True},
    ]
    return {
        "profile": "Cornelius MacIntyre",
        "hardware": hardware,
        "target": target,
        "stages": stages,
        "principles": [
            "local-first and zero incremental software/service cost",
            "modular adapters instead of vendor lock-in",
            "LLM proposes; deterministic systems validate",
            "no voice cloning without explicit authorisation",
            "all avatar/model assets enter the AI-BOM / provenance graph",
        ],
    }


def tool_catalog_dicts() -> list[dict]:
    return [asdict(x) for x in catalog()]
