from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
import uuid

class EmbodiedState(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ACTING = "acting"
    DEGRADED = "degraded"

@dataclass(frozen=True)
class TurnPlan:
    session_id: str
    state_sequence: tuple[str, ...]
    operations: tuple[dict[str, Any], ...]
    safety_gates: tuple[str, ...]


def new_session() -> dict:
    return {
        "session_id": str(uuid.uuid4()),
        "avatar": "Cornelius MacIntyre",
        "state": EmbodiedState.IDLE.value,
        "memory_scope": "session",
        "autonomy": "constrained_execute",
    }


def plan_turn(session_id: str, input_mode: str = "voice", allow_tools: bool = False) -> TurnPlan:
    if input_mode not in {"voice", "text"}:
        raise ValueError("input_mode must be voice or text")
    ops: list[dict[str, Any]] = []
    states: list[str] = []
    if input_mode == "voice":
        states.append(EmbodiedState.LISTENING.value)
        ops.append({"op": "stt", "engine": "whisper.cpp", "requires": ["microphone_consent"]})
    states.append(EmbodiedState.THINKING.value)
    ops.append({"op": "reason", "engine": "Impfy/llama.cpp", "tool_access": "allowlisted" if allow_tools else "none"})
    ops.append({"op": "tts", "engine": "kokoro", "stream": True})
    ops.append({"op": "animate", "engine": "audio2face-3d-or-viseme-fallback", "stream": True})
    states.append(EmbodiedState.SPEAKING.value)
    if allow_tools:
        states.append(EmbodiedState.ACTING.value)
    states.append(EmbodiedState.IDLE.value)
    return TurnPlan(
        session_id=session_id,
        state_sequence=tuple(states),
        operations=tuple(ops),
        safety_gates=("input_consent", "tool_allowlist", "output_policy", "provenance_log"),
    )
