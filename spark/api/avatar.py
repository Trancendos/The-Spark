"""Avatar / embodied-AI routes (SVC-API-AVATAR-001). Domain: embodiment. Separate router so the
avatar pipeline can move to luminous-mastermind-ai without touching Spark's core routes."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from spark.core.db import get_db
from spark.models.entities import EmbodiedSession

router = APIRouter()

from spark.services.avatar_pipeline import cornelius_reference, tool_catalog_dicts, runtime_capabilities, build_plan
from spark.services.embodied_ai import new_session, plan_turn

class AvatarPlanRequest(BaseModel):
    hardware: str = "balanced"
    target: str = "web"

class EmbodiedTurnRequest(BaseModel):
    input_mode: str = "voice"
    allow_tools: bool = False

@router.get("/avatar/cornelius")
def cornelius_profile():
    return {"profile": cornelius_reference(), "runtime": runtime_capabilities()}

@router.get("/avatar/toolchain")
def avatar_toolchain():
    return {"tools": tool_catalog_dicts(), "policy": "curated-zero-cost-local-first"}

@router.post("/avatar/cornelius/plan")
def cornelius_plan(req: AvatarPlanRequest):
    try:
        return build_plan(req.hardware, req.target)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@router.post("/avatar/sessions")
def create_avatar_session(db: Session = Depends(get_db)):
    data = new_session()
    row = EmbodiedSession(session_key=data["session_id"], avatar_name=data["avatar"], state=data["state"], autonomy=data["autonomy"])
    db.add(row); db.commit(); db.refresh(row)
    return data

@router.post("/avatar/sessions/{session_id}/turn")
def avatar_turn(session_id: str, req: EmbodiedTurnRequest, db: Session = Depends(get_db)):
    row = db.query(EmbodiedSession).filter(EmbodiedSession.session_key == session_id).one_or_none()
    if not row:
        raise HTTPException(404, "Embodied session not found")
    try:
        plan = plan_turn(session_id, req.input_mode, req.allow_tools)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    row.state = plan.state_sequence[-1]
    db.commit()
    return {"session_id": plan.session_id, "state_sequence": plan.state_sequence, "operations": plan.operations, "safety_gates": plan.safety_gates}
