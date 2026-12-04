from __future__ import annotations
from dataclasses import dataclass, asdict, field
from typing import Any
import uuid


@dataclass
class PortableTurn:
    identity_id: str
    user_input: str
    system_context: str = ""
    attachments: list[dict[str, Any]] = field(default_factory=list)
    tools: list[dict[str, Any]] = field(default_factory=list)
    required_capabilities: list[str] = field(default_factory=lambda: ["text"])
    conversation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    metadata: dict[str, Any] = field(default_factory=dict)

    def canonical(self) -> dict[str, Any]:
        return asdict(self)


def to_openai_chat(turn: PortableTurn) -> dict[str, Any]:
    messages = []
    if turn.system_context:
        messages.append({"role": "system", "content": turn.system_context})
    messages.append({"role": "user", "content": turn.user_input})
    return {"messages": messages, "tools": turn.tools or None}


def to_openai_responses(turn: PortableTurn) -> dict[str, Any]:
    payload: dict[str, Any] = {"input": turn.user_input}
    if turn.system_context:
        payload["instructions"] = turn.system_context
    if turn.tools:
        payload["tools"] = turn.tools
    return payload


def to_anthropic_messages(turn: PortableTurn) -> dict[str, Any]:
    payload: dict[str, Any] = {"messages": [{"role": "user", "content": turn.user_input}]}
    if turn.system_context:
        payload["system"] = turn.system_context
    if turn.tools:
        payload["tools"] = turn.tools
    return payload
