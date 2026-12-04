import json
from datetime import datetime, UTC
from sqlalchemy.orm import Session
from spark.models.entities import ScheduledJob


ALLOWED_JOB_TYPES = {"estate_sync", "scan", "sbom_refresh", "advisory_recheck", "pattern_analysis", "foresight", "repair", "validation"}


def enqueue(db: Session, job_type: str, target: str = "estate", priority: int = 50, payload: dict | None = None) -> ScheduledJob:
    if job_type not in ALLOWED_JOB_TYPES:
        raise ValueError(f"Unsupported job type: {job_type}")
    job = ScheduledJob(job_type=job_type, target=target, priority=max(0, min(100, priority)), payload_json=json.dumps(payload or {}))
    db.add(job); db.commit(); db.refresh(job)
    return job


def claim_next(db: Session) -> ScheduledJob | None:
    job = db.query(ScheduledJob).filter(ScheduledJob.status == "queued").order_by(ScheduledJob.priority.desc(), ScheduledJob.id.asc()).first()
    if job:
        job.status = "running"; job.started_at = datetime.now(UTC).replace(tzinfo=None); db.commit(); db.refresh(job)
    return job
