from datetime import datetime, UTC
from enum import StrEnum
from sqlalchemy import String, Text, DateTime, Float, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column
from spark.core.db import Base


class FindingStatus(StrEnum):
    OPEN = "open"
    TRIAGED = "triaged"
    REPAIR_PROPOSED = "repair_proposed"
    VALIDATING = "validating"
    VERIFIED = "verified"
    ACCEPTED = "accepted"


class WorkState(StrEnum):
    DISCOVERY = "discovery"
    TRIAGE = "triage"
    INVESTIGATION = "investigation"
    REPAIR_PROPOSED = "repair_proposed"
    VALIDATION = "validation"
    HUMAN_APPROVAL = "human_approval"
    REMEDIATION = "remediation"
    VERIFIED = "verified"
    PREVENTED = "prevented"


class Repository(Base):
    __tablename__ = "repositories"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    provider: Mapped[str] = mapped_column(String(40), default="github", index=True)
    clone_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    web_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    default_branch: Mapped[str] = mapped_column(String(128), default="main")
    language: Mapped[str | None] = mapped_column(String(128), nullable=True)
    archived: Mapped[bool] = mapped_column(default=False)
    health_score: Mapped[float] = mapped_column(Float, default=100.0)
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Finding(Base):
    __tablename__ = "findings"
    # The database, not the application, is the final guard against duplicate findings: two concurrent
    # ingests cannot both insert the same (repository, fingerprint).
    __table_args__ = (
        Index("uq_findings_repo_fingerprint", "repository_id", "fingerprint", unique=True),
        Index("ix_findings_repo_base_key", "repository_id", "base_key"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(255), index=True)
    source: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(40), default=FindingStatus.OPEN.value)
    evidence: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    base_key: Mapped[str] = mapped_column(String(64), default="")
    line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anchor_kind: Mapped[str] = mapped_column(String(16), default="none")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    seen_count: Mapped[int] = mapped_column(Integer, default=1)


class ArchivedFinding(Base):
    """Findings removed from the live table by a migration or merge. Kept for human review, never silently lost."""
    __tablename__ = "archived_findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    original_id: Mapped[int] = mapped_column(Integer, index=True)
    kept_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(80))
    repository_id: Mapped[int] = mapped_column(Integer, index=True)
    fingerprint: Mapped[str] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(40))
    evidence: Mapped[str] = mapped_column(Text, default="")
    original_created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    row_json: Mapped[str] = mapped_column(Text, default="")  # every column of the removed row (scores, line, counters), as JSON
    archived_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))


class WorkItem(Base):
    __tablename__ = "work_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    finding_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(40), default=WorkState.DISCOVERY.value)
    owner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decision_log: Mapped[str] = mapped_column(Text, default="")


class ImmunityRule(Base):
    __tablename__ = "immunity_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    root_cause: Mapped[str] = mapped_column(Text)
    repair_strategy: Mapped[str] = mapped_column(Text)
    validation_strategy: Mapped[str] = mapped_column(Text)
    prevention_strategy: Mapped[str] = mapped_column(Text)
    rule_type: Mapped[str] = mapped_column(String(80), default="policy")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

class SBOMDocument(Base):
    __tablename__ = "sbom_documents"
    __table_args__ = (Index("uq_sbom_repo_content_hash", "repository_id", "content_hash", unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    format: Mapped[str] = mapped_column(String(32), default="cyclonedx")
    spec_version: Mapped[str] = mapped_column(String(32), default="1.6")
    serial_number: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(128), index=True)
    raw_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))


class SBOMComponent(Base):
    __tablename__ = "sbom_components"
    id: Mapped[int] = mapped_column(primary_key=True)
    sbom_id: Mapped[int] = mapped_column(ForeignKey("sbom_documents.id"), index=True)
    bom_ref: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    purl: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    component_type: Mapped[str] = mapped_column(String(80), default="library")
    licenses_json: Mapped[str] = mapped_column(Text, default="[]")


class LogicAssessment(Base):
    __tablename__ = "logic_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    reachability: Mapped[float] = mapped_column(Float, default=0.5)
    epss: Mapped[float] = mapped_column(Float, default=0.0)
    kev: Mapped[float] = mapped_column(Float, default=0.0)
    runtime_exposure: Mapped[float] = mapped_column(Float, default=0.5)
    repo_criticality: Mapped[float] = mapped_column(Float, default=0.5)
    recurrence: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_strength: Mapped[float] = mapped_column(Float, default=0.5)
    probability_score: Mapped[float] = mapped_column(Float, default=0.0)
    accuracy_score: Mapped[float] = mapped_column(Float, default=0.0)
    caveats_json: Mapped[str] = mapped_column(Text, default="[]")
    assessed_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))


class ForesightForecast(Base):
    __tablename__ = "foresight_forecasts"
    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int | None] = mapped_column(ForeignKey("repositories.id"), nullable=True, index=True)
    topic: Mapped[str] = mapped_column(String(255), index=True)
    horizon_days: Mapped[int] = mapped_column(default=90)
    probability: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    impact: Mapped[float] = mapped_column(Float, default=0.0)
    foresight_score: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, default="")
    evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))


class AIBOMSnapshot(Base):
    __tablename__ = "ai_bom_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    document_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))


class ScheduledJob(Base):
    __tablename__ = "scheduled_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(80), index=True)
    target: Mapped[str] = mapped_column(String(512), default="estate")
    status: Mapped[str] = mapped_column(String(40), default="queued", index=True)
    priority: Mapped[int] = mapped_column(default=50)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AvatarAsset(Base):
    __tablename__ = "avatar_assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    avatar_name: Mapped[str] = mapped_column(String(255), index=True)
    asset_type: Mapped[str] = mapped_column(String(80), index=True)
    path: Mapped[str] = mapped_column(String(1024))
    content_hash: Mapped[str] = mapped_column(String(128), index=True)
    license: Mapped[str] = mapped_column(String(128), default="user_provided")
    provenance: Mapped[str] = mapped_column(Text, default="")
    approved: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))


class EmbodiedSession(Base):
    __tablename__ = "embodied_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    avatar_name: Mapped[str] = mapped_column(String(255), default="Cornelius MacIntyre")
    state: Mapped[str] = mapped_column(String(40), default="idle")
    autonomy: Mapped[str] = mapped_column(String(80), default="constrained_execute")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
