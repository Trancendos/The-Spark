"""SVC-FLEET-001 HTTP surface. Read-only registry + ledger, and a DRY-RUN evaluator.

The evaluator is hard-wired to observe/propose against an in-memory flag set and a
throw-away audit log: it cannot touch a real flag file or execute anything.
"""
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from spark.fleet.ledger import promotion_blockers, validate
from spark.fleet.registry import STATES, FleetConfigError, load_fleet
from spark.fleet.remediation import AuditLog, AuditLogError, FlagChange, MemoryFlagProvider, Policy, RemediationEngine, Signal

router = APIRouter(prefix="/fleet", tags=["fleet"])
MAX_ITEMS = 200  # bounds the dry-run evaluator's work per request


def _fleet():
    """Load the registry, mapping a broken config file to a clear 503 instead of an opaque 500."""
    try:
        return load_fleet()
    except (FleetConfigError, ValueError) as exc:
        raise HTTPException(503, f"fleet registry unavailable: {exc}") from exc


@router.get("")
def fleet_overview():
    fleet = _fleet()
    return {
        "meta": fleet.meta,
        "policy": fleet.policy,
        "roles": fleet.roles,
        "servers": [asdict(s) for s in fleet.servers.values()],
    }


@router.get("/ledger")
def fleet_ledger():
    return validate(_fleet()).to_dict()


@router.get("/servers/{server_id}/promotion")
def promotion(server_id: str, target: str = "verified"):
    fleet = _fleet()
    server = fleet.servers.get(server_id)
    if server is None:
        raise HTTPException(404, "unknown server")
    if target not in STATES:
        raise HTTPException(422, f"target must be one of {STATES}")
    blockers = promotion_blockers(server, target)
    return {"id": server_id, "from": server.state, "to": target, "allowed": not blockers, "blockers": blockers}


class SignalIn(BaseModel):
    service: str
    error_rate: float = Field(ge=0, le=1)
    samples: int = Field(ge=0)
    baseline_error_rate: float = Field(default=0.0, ge=0, le=1)
    environment: str = "production"


class ChangeIn(BaseModel):
    flag_key: str
    seconds_ago: float = Field(ge=0)
    changed_by: str = "unknown"
    environment: str = "production"
    affects: list[str] = Field(default_factory=list, max_length=MAX_ITEMS)


class EvaluateIn(BaseModel):
    signal: SignalIn
    changes: list[ChangeIn] = Field(max_length=MAX_ITEMS)
    flags: dict[str, bool] = Field(max_length=MAX_ITEMS)
    autonomy: Literal["observe", "propose"] = "propose"


@router.post("/remediation/evaluate")
def evaluate(body: EvaluateIn):
    now = 1_000_000.0  # fixed clock: dry runs are reproducible
    unknown = {c.flag_key for c in body.changes} - body.flags.keys()
    if unknown:
        raise HTTPException(422, f"flags missing from 'flags': {sorted(unknown)}")
    with tempfile.TemporaryDirectory() as tmp:
        engine = RemediationEngine(MemoryFlagProvider(body.flags), AuditLog(Path(tmp) / "dry-run.jsonl", clock=lambda: now), Policy(), clock=lambda: now)
        try:
            decisions = engine.evaluate(
                Signal(**body.signal.model_dump()),
                [FlagChange(c.flag_key, now - c.seconds_ago, c.changed_by, c.environment, tuple(c.affects)) for c in body.changes],
                autonomy=body.autonomy,
            )
        except (AuditLogError, OSError):
            raise HTTPException(503, "audit log unavailable; dry run not evaluated") from None
    return {"dry_run": True, "decisions": [asdict(d) for d in decisions]}
