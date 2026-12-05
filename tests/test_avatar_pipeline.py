from spark.services.avatar_pipeline import cornelius_reference, build_plan, tool_catalog_dicts
from spark.services.embodied_ai import new_session, plan_turn


def test_cornelius_reference_is_hashed():
    ref = cornelius_reference()
    assert ref["present"] is True
    assert len(ref["sha256"]) == 64
    assert ref["source"] == "user_provided_reference"


def test_gpu_plan_prefers_local_audio2face():
    plan = build_plan("gpu", "web")
    face = next(s for s in plan["stages"] if s["stage"] == "facial_animation")
    assert face["tool"] == "audio2face-3d"
    assert "no voice cloning" in " ".join(plan["principles"]).lower()


def test_toolchain_is_modular_and_zero_cost():
    tools = tool_catalog_dicts()
    ids = {t["id"] for t in tools}
    assert {"whisper.cpp", "llama.cpp", "three-vrm", "audio2face-3d"}.issubset(ids)
    assert all(t["zero_cost"] for t in tools)


def test_embodied_turn_keeps_tools_allowlisted():
    sess = new_session()
    plan = plan_turn(sess["session_id"], "voice", allow_tools=True)
    reason = next(op for op in plan.operations if op["op"] == "reason")
    assert reason["tool_access"] == "allowlisted"
    assert "provenance_log" in plan.safety_gates
