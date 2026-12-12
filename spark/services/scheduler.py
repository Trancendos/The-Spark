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
    """Claim the next queued job atomically.

    The UPDATE is conditional on the row still being ``queued``; only the caller whose UPDATE changes
    a row owns the job, so two concurrent workers can never both receive it.
    """
    for _ in range(5):  # a lost race just means another worker took that row; try the next one
        candidate = (
            db.query(ScheduledJob.id)
            .filter(ScheduledJob.status == "queued")
            .order_by(ScheduledJob.priority.desc(), ScheduledJob.id.asc())
            .first()
        )
        if candidate is None:
            return None
        started = datetime.now(UTC).replace(tzinfo=None)
        won = (
            db.query(ScheduledJob)
            .filter(ScheduledJob.id == candidate[0], ScheduledJob.status == "queued")
            .update({"status": "running", "started_at": started}, synchronize_session=False)
        )
        db.commit()
        if won == 1:
            return db.get(ScheduledJob, candidate[0])
    return None
