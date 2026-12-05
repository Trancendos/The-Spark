"""Finding persistence with drift-tolerant de-duplication (SVC-FIND-STORE-001).

Ingest used to be "insert unless the exact fingerprint exists". That fails two ways: a finding whose line
number moved after an unrelated edit looked brand new, and two concurrent ingests could both insert. Here:

1. exact fingerprint match -> same finding, refresh last_seen;
2. otherwise a finding of the same rule, file and message that is not claimed by anything else in this batch,
   whose last known line is within ``DRIFT_LINES`` -> the same finding that moved, so follow it;
3. otherwise a new finding.

The database unique index (repository_id, fingerprint) is the final guard: an insert that loses a race is
caught and counted as a duplicate rather than failing the request.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from spark.models.entities import Finding
from spark.scanners.base import ScanFinding

DRIFT_LINES = 25  # how far a line-anchored finding may move and still count as the same finding


@dataclass
class IngestResult:
    imported: int = 0
    duplicates: int = 0
    moved: int = 0


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _touch(existing: Finding, sf: ScanFinding) -> None:
    existing.last_seen_at = _now()
    # Incremented by the database from the committed value, so two concurrent ingests both count.
    existing.seen_count = func.coalesce(Finding.seen_count, 1) + 1
    if sf.line is not None:
        existing.line = sf.line


def store_findings(db: Session, repository_id: int, scanned: list[ScanFinding]) -> IngestResult:
    result = IngestResult()
    by_fp = {f.fingerprint: f for f in db.query(Finding).filter(
        Finding.repository_id == repository_id, Finding.fingerprint.in_([s.fingerprint for s in scanned] or [""])
    )}
    claimed: set[int] = set()
    unmatched: list[ScanFinding] = []
    batch_fps: set[str] = set()

    for sf in scanned:
        if sf.fingerprint in batch_fps:  # identical fingerprint twice in one request
            result.duplicates += 1
            continue
        batch_fps.add(sf.fingerprint)
        existing = by_fp.get(sf.fingerprint)
        if existing is not None:
            claimed.add(existing.id)
            _touch(existing, sf)
            result.duplicates += 1
        else:
            unmatched.append(sf)

    # Step 2: follow findings that moved. Only line-anchored ones need this; scanner- and snippet-anchored
    # fingerprints already survive a move. Pair nearest-first, one-to-one, so two similar findings cannot both
    # claim the same old row.
    movable = [sf for sf in unmatched if sf.anchor_kind == "line" and sf.base_key and sf.line is not None]
    candidates: list[tuple[int, int, int, ScanFinding, Finding]] = []
    if movable:
        keys = {sf.base_key for sf in movable}
        olds = db.query(Finding).filter(Finding.repository_id == repository_id, Finding.base_key.in_(keys), Finding.anchor_kind == "line").all()
        for i, sf in enumerate(movable):
            for old in olds:
                if old.base_key == sf.base_key and old.line is not None and old.id not in claimed:
                    distance = abs(old.line - sf.line)
                    if distance <= DRIFT_LINES:
                        candidates.append((distance, sf.line, old.line, sf, old))
    followed: set[int] = set()
    for distance, _, _, sf, old in sorted(candidates, key=lambda c: (c[0], c[1], c[2])):
        if id(sf) in followed or old.id in claimed:
            continue
        # A new fingerprint is only adopted if nothing else holds it, keeping the unique index satisfied.
        if db.query(Finding.id).filter(Finding.repository_id == repository_id, Finding.fingerprint == sf.fingerprint).first():
            continue
        try:
            with db.begin_nested():  # a concurrent ingest may claim this fingerprint first: lose the race alone
                old.fingerprint = sf.fingerprint
                _touch(old, sf)
                db.flush()
        except IntegrityError:
            continue  # not followed: the finding is then handled as new and reported as a duplicate if it exists
        claimed.add(old.id)
        followed.add(id(sf))
        result.moved += 1
        result.duplicates += 1
    unmatched = [sf for sf in unmatched if id(sf) not in followed]

    # Step 3: genuinely new findings. A savepoint per insert lets a lost race fail alone.
    for sf in unmatched:
        row = Finding(
            repository_id=repository_id, fingerprint=sf.fingerprint, source=sf.source, category=sf.category,
            title=sf.title, severity=sf.severity, confidence=sf.confidence, evidence=sf.evidence,
            base_key=sf.base_key, line=sf.line, anchor_kind=sf.anchor_kind, last_seen_at=_now(), seen_count=1,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
            result.imported += 1
        except IntegrityError:
            result.duplicates += 1
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()  # leave the session usable and nothing half-written
        raise
    return result
