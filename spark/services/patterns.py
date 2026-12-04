from __future__ import annotations

from collections import defaultdict
from sqlalchemy.orm import Session
from spark.models.entities import Finding, Repository


def cross_repo_patterns(db: Session, minimum_occurrences: int = 2) -> list[dict]:
    rows = (
        db.query(Finding, Repository)
        .join(Repository, Repository.id == Finding.repository_id)
        .all()
    )
    grouped: dict[tuple[str, str, str], list[tuple[Finding, Repository]]] = defaultdict(list)
    for finding, repo in rows:
        grouped[(finding.category, finding.title, finding.source)].append((finding, repo))

    patterns = []
    for (category, title, source), matches in grouped.items():
        repo_names = sorted({repo.full_name for _, repo in matches})
        if len(repo_names) < minimum_occurrences:
            continue
        patterns.append({
            "category": category,
            "title": title,
            "source": source,
            "repositories": repo_names,
            "occurrences": len(matches),
            "systemic": True,
            "priority": round(sum(f.risk_score for f, _ in matches) / max(len(matches), 1), 2),
        })
    return sorted(patterns, key=lambda x: (x["occurrences"], x["priority"]), reverse=True)
