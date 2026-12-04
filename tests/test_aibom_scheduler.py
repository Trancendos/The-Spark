from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from spark.core.db import Base
from spark.services.aibom import generate_ai_bom
from spark.services.scheduler import enqueue, claim_next


def test_ai_bom_marks_missing_model_without_inventing_provenance(tmp_path):
    doc = generate_ai_bom(str(tmp_path / "missing.gguf"), skills=[{"id": "repair", "permissions": ["workspace:write"]}])
    model = next(x for x in doc["components"] if x["bom-ref"] == "impfy:gguf")
    props = {x["name"]: x["value"] for x in model["properties"]}
    assert props["spark:ai:present"] == "false"
    assert model["hashes"] == []


def test_scheduler_claims_highest_priority_first():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    enqueue(db, "scan", "org/low", 10)
    enqueue(db, "foresight", "estate", 90)
    claimed = claim_next(db)
    assert claimed.job_type == "foresight"
    assert claimed.status == "running"
