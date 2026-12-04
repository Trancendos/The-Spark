from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from spark.core.db import Base
from spark.models.entities import Repository, Finding
from spark.services.patterns import cross_repo_patterns


def test_cross_repo_pattern_detection():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    a = Repository(full_name="org/a")
    b = Repository(full_name="org/b")
    db.add_all([a, b]); db.flush()
    db.add_all([
        Finding(repository_id=a.id, fingerprint="a1", source="osv", category="dependency", title="CVE-X", severity="high", risk_score=8),
        Finding(repository_id=b.id, fingerprint="b1", source="osv", category="dependency", title="CVE-X", severity="high", risk_score=7),
    ])
    db.commit()
    result = cross_repo_patterns(db)
    assert len(result) == 1
    assert result[0]["systemic"] is True
    assert result[0]["occurrences"] == 2
