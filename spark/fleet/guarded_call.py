"""FN-FLEET-GUARD-002 - tier/approval gate and payload guard, composed.

``registry.authorize`` answers "may this actor call this tool on this server at all?".
``payload_guard`` answers "does what is being sent look like an attack?". They stay separate
nano-services; this module is the only place they meet, so either can be vendored or replaced
alone.

Order: the cheap tier/approval check runs first. Only an authorised call is scanned.

* ``block``  - never proceeds; a human approval does not override it.
* ``review`` - proceeds only with ``human_approved=True``.
* ``allow``  - proceeds.
"""
from __future__ import annotations

from typing import Any

from spark.fleet.payload_guard import decide, scan_payload
from spark.fleet.registry import FleetServer, authorize


def guarded_authorize(
    server: FleetServer,
    tool: str,
    arguments: Any,
    *,
    actor_tier: int,
    human_approved: bool = False,
    allow_code: bool = False,
) -> tuple[bool, str]:
    """Return (allowed, reason). ``reason`` is a stable code safe to log (no payload text)."""
    allowed, reason = authorize(server, tool, actor_tier=actor_tier, human_approved=human_approved)
    if not allowed:
        return False, reason
    decision = decide(scan_payload(arguments), allow_code=allow_code)
    if decision.action == "allow":
        return True, reason
    if decision.action == "review" and human_approved:
        return True, f"{reason}+payload-review-approved"
    prefix = "payload-blocked" if decision.action == "block" else "payload-needs-review"
    return False, f"{prefix}:{','.join(decision.reasons)}"
