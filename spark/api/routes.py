from spark.core.fsutil import safe_exists
import threading
from datetime import datetime
from dataclasses import asdict
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from spark import __version__
from spark.core.config import settings
from spark.core.db import get_db
from spark.models.entities import Repository, Finding, WorkItem, ImmunityRule, AvatarAsset, EmbodiedSession
from spark.ai.imfy import ImfyClient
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


class ImfyRequest(BaseModel):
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
    return {"service": "The Spark", "ai": "Imfy", "status": "ok", "version": __version__}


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


_workspace_locks: dict[str, threading.Lock] = {}
_workspace_locks_guard = threading.Lock()


def _workspace_lock(full_name: str) -> threading.Lock:
    """One lock per repository, so two requests cannot clone into the same directory but other repositories run in parallel."""
    with _workspace_locks_guard:
        return _workspace_locks.setdefault(full_name, threading.Lock())


@router.post("/workspaces")
def prepare_workspace(req: WorkspaceRequest, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.full_name == req.full_name).one_or_none()
    if not repo or not repo.clone_url:
        raise HTTPException(404, "Repository not found or clone URL unavailable")
    full_name, clone_url, default_branch = repo.full_name, repo.clone_url, repo.default_branch
    db.rollback()  # end the read transaction: BEGIN IMMEDIATE holds the SQLite write lock until then, and Git can be slow
    try:
        with _workspace_lock(full_name):
            manager = WorkspaceManager()
            ws = manager.clone_or_refresh(full_name, clone_url, default_branch)
            result = {
                "repository": full_name,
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
    if not safe_exists(path):
        raise HTTPException(404, "Validation path does not exist or cannot be accessed")
    if not req.execute:
        return {"path": str(path), "plan": validation_plan(path), "executed": False}
    # Executing build/test scripts is only allowed inside the managed workspace root, never an arbitrary host path.
    if not path.resolve().is_relative_to(Path(settings.workspace_root).resolve()):
        raise HTTPException(403, "execution is limited to the workspace root")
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


@router.post("/imfy/chat")
async def imfy_chat(req: ImfyRequest):
    try:
        answer = await ImfyClient().chat(req.prompt, req.context)
    except Exception as exc:
        raise HTTPException(503, f"Imfy runtime unavailable: {exc}")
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


@router.get("/imfy/status")
def imfy_status():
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
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from spark.services.finding_store import store_findings
from spark.services.ingestion import MalformedSarif, parse_sarif, parse_cyclonedx, document_hash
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
    try:
        scanned = parse_sarif(req.document)
    except MalformedSarif as exc:
        raise HTTPException(422, f"Malformed SARIF: {exc}")
    try:
        result = store_findings(db, repo.id, scanned)
    except SQLAlchemyError:
        raise HTTPException(503, "Database unavailable; nothing was stored. Retry the ingest.")
    return {"repository": repo.full_name, "imported": result.imported, "duplicates": result.duplicates, "moved": result.moved}


@router.post("/ingest/cyclonedx")
def ingest_cyclonedx(req: CycloneDXIngestRequest, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == req.repository_id).one_or_none()
    if not repo:
        raise HTTPException(404, "Repository not found")
    try:
        components = parse_cyclonedx(req.document)  # validate before anything is written
    except MalformedSarif as exc:
        raise HTTPException(422, f"Malformed CycloneDX: {exc}")
    h = document_hash(req.document)
    existing = db.query(SBOMDocument).filter(SBOMDocument.repository_id == repo.id, SBOMDocument.content_hash == h).one_or_none()
    if existing:
        return {"repository": repo.full_name, "sbom_id": existing.id, "existing": True}
    sbom = SBOMDocument(repository_id=repo.id, format="cyclonedx", spec_version=str(req.document.get("specVersion", "unknown")),
                        serial_number=req.document.get("serialNumber"), content_hash=h, raw_json=json.dumps(req.document, sort_keys=True))
    try:
        db.add(sbom); db.flush()  # the unique index can reject the document here, so the recovery must cover the flush
        for comp in components:
            db.add(SBOMComponent(sbom_id=sbom.id, bom_ref=comp.bom_ref, name=comp.name, version=comp.version,
                                 purl=comp.purl, component_type=comp.component_type, licenses_json=json.dumps(comp.licenses)))
        db.commit()
    except IntegrityError:  # a concurrent identical upload won the race; the unique index kept the first
        db.rollback()
        winner = db.query(SBOMDocument).filter(SBOMDocument.repository_id == repo.id, SBOMDocument.content_hash == h).one()
        return {"repository": repo.full_name, "sbom_id": winner.id, "existing": True}
    db.refresh(sbom)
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


# --- Composition root: domain routers are mounted here and nowhere else ---
from spark.api.avatar import router as avatar_router  # noqa: E402
from spark.api.hub import router as hub_router  # noqa: E402

router.include_router(avatar_router)
router.include_router(hub_router)
