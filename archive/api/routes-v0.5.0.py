from datetime import datetime
from dataclasses import asdict
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from spark.core.db import get_db
from spark.models.entities import Repository, Finding, WorkItem, ImmunityRule, AvatarAsset, EmbodiedSession
from spark.ai.impfy import ImpfyClient
from spark.services.immunity import build_immunity_rule
from spark.ai.runtime import GGUFLocalRuntime
from spark.scanners.builtin import capabilities
from spark.services.providers import configured_providers
from spark.services.patterns import cross_repo_patterns
from spark.services.ecosystems import detect_ecosystems
from spark.services.validation import validation_plan, execute_validation
from spark.services.dependency_policy import policy_for
from spark.services.tool_catalog import catalog
from spark.services.workspace import WorkspaceManager

router = APIRouter()


class ImpfyRequest(BaseModel):
    prompt: str
    context: str = ""


class ImmunityRequest(BaseModel):
    category: str
    root_cause: str
    repair: str
    validation: str
    prevention: str


class WorkspaceRequest(BaseModel):
    full_name: str
    create_repair_branch: str | None = None


class ValidateRequest(BaseModel):
    path: str
    execute: bool = False


@router.get("/health")
def health():
    return {"service": "The Spark", "ai": "Impfy", "status": "ok", "version": "0.5.0"}


@router.get("/estate")
def estate(db: Session = Depends(get_db)):
    repos = db.query(Repository).all()
    findings = db.query(Finding).all()
    by_provider: dict[str, int] = {}
    for repo in repos:
        by_provider[repo.provider] = by_provider.get(repo.provider, 0) + 1
    return {
        "repositories": len(repos),
        "repositories_by_provider": by_provider,
        "open_findings": len([f for f in findings if f.status != "verified"]),
        "average_health": round(sum(r.health_score for r in repos) / len(repos), 2) if repos else 100.0,
        "systemic_patterns": len(cross_repo_patterns(db)),
    }


@router.post("/estate/sync")
async def sync_estate(db: Session = Depends(get_db)):
    totals: dict[str, int] = {}
    errors: list[dict] = []
    for provider in configured_providers():
        name = getattr(provider, "name", provider.__class__.__name__)
        try:
            repos = await provider.list_repositories()
            totals[name] = len(repos)
            for item in repos:
                repo = db.query(Repository).filter(Repository.full_name == item.full_name).one_or_none()
                if not repo:
                    repo = Repository(full_name=item.full_name)
                    db.add(repo)
                repo.provider = item.provider
                repo.clone_url = item.clone_url
                repo.web_url = item.web_url
                repo.default_branch = item.default_branch or "main"
                repo.language = item.language
                repo.archived = item.archived
                repo.last_scanned_at = datetime.utcnow()
            db.commit()
        except Exception as exc:
            db.rollback()
            errors.append({"provider": name, "error": str(exc)})
    return {"synced": totals, "errors": errors}


@router.post("/estate/sync-github")
async def sync_github_compat(db: Session = Depends(get_db)):
    """Compatibility route retained for v0.1 clients; now uses the multi-forge sync."""
    return await sync_estate(db)


@router.get("/repositories")
def repositories(db: Session = Depends(get_db)):
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "full_name": r.full_name,
            "default_branch": r.default_branch,
            "language": r.language,
            "health_score": r.health_score,
            "archived": r.archived,
            "web_url": r.web_url,
        }
        for r in db.query(Repository).order_by(Repository.provider, Repository.full_name).all()
    ]


@router.post("/workspaces")
def prepare_workspace(req: WorkspaceRequest, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.full_name == req.full_name).one_or_none()
    if not repo or not repo.clone_url:
        raise HTTPException(404, "Repository not found or clone URL unavailable")
    try:
        manager = WorkspaceManager()
        ws = manager.clone_or_refresh(repo.full_name, repo.clone_url, repo.default_branch)
        result = {
            "repository": repo.full_name,
            "workspace": str(ws.path),
            "ecosystems": detect_ecosystems(ws.path),
            "validation_plan": validation_plan(ws.path),
        }
        if req.create_repair_branch:
            result["repair_worktree"] = str(manager.create_repair_worktree(ws, req.create_repair_branch))
        return result
    except Exception as exc:
        raise HTTPException(500, f"Workspace preparation failed: {exc}")


@router.post("/validate")
def validate(req: ValidateRequest):
    path = Path(req.path)
    if not path.exists():
        raise HTTPException(404, "Validation path does not exist")
    if not req.execute:
        return {"path": str(path), "plan": validation_plan(path), "executed": False}
    try:
        return {"path": str(path), "executed": True, **execute_validation(path)}
    except Exception as exc:
        raise HTTPException(500, f"Validation failed: {exc}")


@router.get("/ecosystems/policy/{ecosystem}")
def ecosystem_policy(ecosystem: str):
    return policy_for(ecosystem)


@router.get("/patterns")
def patterns(db: Session = Depends(get_db)):
    return {"patterns": cross_repo_patterns(db)}


@router.get("/kanban")
def kanban(db: Session = Depends(get_db)):
    items = db.query(WorkItem).all()
    board: dict[str, list] = {}
    for item in items:
        board.setdefault(item.state, []).append({"id": item.id, "title": item.title, "finding_id": item.finding_id})
    return board


@router.post("/impfy/chat")
async def impfy_chat(req: ImpfyRequest):
    try:
        answer = await ImpfyClient().chat(req.prompt, req.context)
    except Exception as exc:
        raise HTTPException(503, f"Impfy runtime unavailable: {exc}")
    return {"answer": answer}


@router.post("/immunity")
def create_immunity(req: ImmunityRequest, db: Session = Depends(get_db)):
    data = build_immunity_rule(req.category, req.root_cause, req.repair, req.validation, req.prevention)
    existing = db.query(ImmunityRule).filter(ImmunityRule.fingerprint == data["fingerprint"]).one_or_none()
    if existing:
        return {"id": existing.id, "fingerprint": existing.fingerprint, "existing": True}
    rule = ImmunityRule(**data)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "fingerprint": rule.fingerprint, "existing": False}


@router.get("/impfy/status")
def impfy_status():
    return GGUFLocalRuntime().status()


@router.get("/scanners")
def scanners():
    return {"scanners": capabilities()}


@router.get("/tools/catalog")
def tools_catalog():
    return {"policy": "curated-only", "tools": catalog()}

# --- Spark Intelligence Fabric v0.3 ---
import hashlib
import json
from typing import Any
from spark.models.entities import SBOMDocument, SBOMComponent, LogicAssessment, ForesightForecast, AIBOMSnapshot, ScheduledJob
from spark.services.ingestion import parse_sarif, parse_cyclonedx, document_hash
from spark.services.probability import ProbabilityFactors
from spark.services.logic_cores import assess_logic
from spark.services.foresight import calculate_foresight
from spark.services.aibom import generate_ai_bom
from spark.services.scheduler import enqueue, claim_next


class SarifIngestRequest(BaseModel):
    repository_id: int
    document: dict[str, Any]


class CycloneDXIngestRequest(BaseModel):
    repository_id: int
    document: dict[str, Any]


class LogicRequest(BaseModel):
    finding_id: int | None = None
    reachability: float = 0.5
    epss: float = 0.0
    kev: float = 0.0
    runtime_exposure: float = 0.5
    repo_criticality: float = 0.5
    recurrence: float = 0.0
    evidence_strength: float = 0.5
    independent_sources: int = 1
    deterministic_validation: bool = False
    contradictory_evidence: bool = False


class ForesightRequest(BaseModel):
    repository_id: int | None = None
    topic: str
    probability: float
    logic_accuracy: float
    impact: float
    trend_strength: float
    horizon_days: int = 90
    rationale: str = ""
    evidence: list[dict[str, Any] | str] = []
    persist: bool = True


class JobRequest(BaseModel):
    job_type: str
    target: str = "estate"
    priority: int = 50
    payload: dict[str, Any] = {}


@router.post("/ingest/sarif")
def ingest_sarif(req: SarifIngestRequest, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == req.repository_id).one_or_none()
    if not repo:
        raise HTTPException(404, "Repository not found")
    imported = 0
    duplicates = 0
    for sf in parse_sarif(req.document):
        existing = db.query(Finding).filter(Finding.repository_id == repo.id, Finding.fingerprint == sf.fingerprint).one_or_none()
        if existing:
            duplicates += 1
            continue
        db.add(Finding(repository_id=repo.id, fingerprint=sf.fingerprint, source=sf.source, category=sf.category,
                       title=sf.title, severity=sf.severity, confidence=sf.confidence, evidence=sf.evidence))
        imported += 1
    db.commit()
    return {"repository": repo.full_name, "imported": imported, "duplicates": duplicates}


@router.post("/ingest/cyclonedx")
def ingest_cyclonedx(req: CycloneDXIngestRequest, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == req.repository_id).one_or_none()
    if not repo:
        raise HTTPException(404, "Repository not found")
    h = document_hash(req.document)
    existing = db.query(SBOMDocument).filter(SBOMDocument.repository_id == repo.id, SBOMDocument.content_hash == h).one_or_none()
    if existing:
        return {"repository": repo.full_name, "sbom_id": existing.id, "existing": True}
    sbom = SBOMDocument(repository_id=repo.id, format="cyclonedx", spec_version=str(req.document.get("specVersion", "unknown")),
                        serial_number=req.document.get("serialNumber"), content_hash=h, raw_json=json.dumps(req.document, sort_keys=True))
    db.add(sbom); db.flush()
    components = parse_cyclonedx(req.document)
    for comp in components:
        db.add(SBOMComponent(sbom_id=sbom.id, bom_ref=comp.bom_ref, name=comp.name, version=comp.version,
                             purl=comp.purl, component_type=comp.component_type, licenses_json=json.dumps(comp.licenses)))
    db.commit(); db.refresh(sbom)
    return {"repository": repo.full_name, "sbom_id": sbom.id, "components": len(components), "existing": False}


@router.get("/sboms/{repository_id}")
def repository_sboms(repository_id: int, db: Session = Depends(get_db)):
    docs = db.query(SBOMDocument).filter(SBOMDocument.repository_id == repository_id).order_by(SBOMDocument.id.desc()).all()
    return [{"id": d.id, "format": d.format, "spec_version": d.spec_version, "content_hash": d.content_hash, "created_at": d.created_at} for d in docs]


@router.post("/logic/assess")
def logic_assess(req: LogicRequest, db: Session = Depends(get_db)):
    factors = ProbabilityFactors(req.reachability, req.epss, req.kev, req.runtime_exposure, req.repo_criticality, req.recurrence)
    result = assess_logic(factors=factors, evidence_strength=req.evidence_strength, independent_sources=req.independent_sources,
                          deterministic_validation=req.deterministic_validation, contradictory_evidence=req.contradictory_evidence)
    if req.finding_id is not None:
        finding = db.query(Finding).filter(Finding.id == req.finding_id).one_or_none()
        if not finding:
            raise HTTPException(404, "Finding not found")
        row = LogicAssessment(finding_id=req.finding_id, reachability=req.reachability, epss=req.epss, kev=req.kev,
                              runtime_exposure=req.runtime_exposure, repo_criticality=req.repo_criticality, recurrence=req.recurrence,
                              evidence_strength=req.evidence_strength, probability_score=result.probability,
                              accuracy_score=result.accuracy, caveats_json=json.dumps(result.caveats))
        db.add(row); finding.confidence = result.accuracy; db.commit(); db.refresh(row)
        return {**result.as_dict(), "assessment_id": row.id}
    return result.as_dict()


@router.post("/foresight")
def foresight(req: ForesightRequest, db: Session = Depends(get_db)):
    result = calculate_foresight(probability=req.probability, logic_accuracy=req.logic_accuracy, impact=req.impact,
                                 trend_strength=req.trend_strength, horizon_days=req.horizon_days)
    data = result.as_dict()
    if req.persist:
        row = ForesightForecast(repository_id=req.repository_id, topic=req.topic, horizon_days=result.horizon_days,
                                probability=result.probability, confidence=result.confidence, impact=result.impact,
                                foresight_score=result.score, rationale=req.rationale, evidence_json=json.dumps(req.evidence))
        db.add(row); db.commit(); db.refresh(row); data["forecast_id"] = row.id
    return data


@router.get("/foresight")
def foresight_list(db: Session = Depends(get_db)):
    rows = db.query(ForesightForecast).order_by(ForesightForecast.foresight_score.desc(), ForesightForecast.id.desc()).limit(100).all()
    return [{"id": r.id, "repository_id": r.repository_id, "topic": r.topic, "horizon_days": r.horizon_days,
             "probability": r.probability, "confidence": r.confidence, "impact": r.impact,
             "score": r.foresight_score, "rationale": r.rationale} for r in rows]


@router.get("/ai-bom")
def ai_bom(persist: bool = False, db: Session = Depends(get_db)):
    document = generate_ai_bom()
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"))
    h = hashlib.sha256(canonical.encode()).hexdigest()
    if persist:
        existing = db.query(AIBOMSnapshot).filter(AIBOMSnapshot.content_hash == h).one_or_none()
        if not existing:
            db.add(AIBOMSnapshot(content_hash=h, document_json=canonical)); db.commit()
    return {"content_hash": h, "document": document}


@router.post("/jobs")
def create_job(req: JobRequest, db: Session = Depends(get_db)):
    try:
        job = enqueue(db, req.job_type, req.target, req.priority, req.payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"id": job.id, "job_type": job.job_type, "target": job.target, "status": job.status, "priority": job.priority}


@router.post("/jobs/claim")
def claim_job(db: Session = Depends(get_db)):
    job = claim_next(db)
    if not job:
        return {"job": None}
    return {"job": {"id": job.id, "job_type": job.job_type, "target": job.target, "status": job.status,
                    "priority": job.priority, "payload": json.loads(job.payload_json)}}


@router.get("/jobs")
def jobs(db: Session = Depends(get_db)):
    rows = db.query(ScheduledJob).order_by(ScheduledJob.id.desc()).limit(100).all()
    return [{"id": j.id, "job_type": j.job_type, "target": j.target, "status": j.status, "priority": j.priority,
             "created_at": j.created_at, "started_at": j.started_at, "completed_at": j.completed_at} for j in rows]


# --- Cornelius Digital Human / Embodied AI v0.4 ---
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

# --- Turing's Hub Multi-Adaptive AI Fabric v0.5 ---
from spark.services.turings_hub import provider_dicts, hub_blueprint, generic_identity_template, resolve_provider
from spark.services.model_router import RouteRequest as HubRouteRequest, route as hub_route
from spark.services.portable_envelope import PortableTurn, to_openai_chat, to_openai_responses, to_anthropic_messages

class HubRouteAPIRequest(BaseModel):
    required_capabilities: list[str] = ["text"]
    local_first: bool = True
    require_zero_cost: bool = True
    allow_cloud: bool = False
    preferred_provider: str | None = None
    privacy_sensitive: bool = True

class IdentityBlueprintRequest(BaseModel):
    id: str
    display_name: str
    role: str
    domains: list[str] = []
    avatar_id: str | None = None
    preferred_capabilities: list[str] = ["text", "tools", "structured_output"]
    autonomy: str = "propose"
    provider_policy: str = "local_first"
    memory_scope: str = "profile"
    traits: dict[str, Any] = {}

class PortableTurnRequest(BaseModel):
    identity_id: str
    user_input: str
    system_context: str = ""
    attachments: list[dict[str, Any]] = []
    tools: list[dict[str, Any]] = []
    required_capabilities: list[str] = ["text"]
    metadata: dict[str, Any] = {}

@router.get("/turings-hub")
def turings_hub_overview():
    return hub_blueprint()

@router.get("/turings-hub/providers")
def turings_hub_providers():
    return {"providers": provider_dicts(), "policy": "local-first-zero-cost-by-default"}

@router.get("/turings-hub/providers/{provider_name}")
def turings_hub_provider(provider_name: str):
    provider = resolve_provider(provider_name)
    if not provider:
        raise HTTPException(404, "Provider not found")
    data = provider_dicts()
    return next(item for item in data if item["id"] == provider.id)

@router.post("/turings-hub/route")
def turings_hub_route(req: HubRouteAPIRequest):
    return hub_route(HubRouteRequest(
        required_capabilities=tuple(req.required_capabilities),
        local_first=req.local_first,
        require_zero_cost=req.require_zero_cost,
        allow_cloud=req.allow_cloud,
        preferred_provider=req.preferred_provider,
        privacy_sensitive=req.privacy_sensitive,
    ))

@router.post("/turings-hub/identities/blueprint")
def turings_hub_identity(req: IdentityBlueprintRequest):
    identity = generic_identity_template(
        req.id, req.display_name, req.role,
        domains=tuple(req.domains), avatar_id=req.avatar_id,
        preferred_capabilities=tuple(req.preferred_capabilities),
        autonomy=req.autonomy, provider_policy=req.provider_policy,
        memory_scope=req.memory_scope, traits=req.traits,
    )
    return {**asdict(identity), "fingerprint": identity.fingerprint}

@router.post("/turings-hub/translate")
def turings_hub_translate(req: PortableTurnRequest):
    turn = PortableTurn(
        identity_id=req.identity_id, user_input=req.user_input,
        system_context=req.system_context, attachments=req.attachments,
        tools=req.tools, required_capabilities=req.required_capabilities,
        metadata=req.metadata,
    )
    return {
        "canonical": turn.canonical(),
        "openai_chat": to_openai_chat(turn),
        "openai_responses": to_openai_responses(turn),
        "anthropic_messages": to_anthropic_messages(turn),
    }
