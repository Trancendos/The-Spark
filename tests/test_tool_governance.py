from spark.services.tool_governance import ToolCandidate, evaluate_candidate


def test_unknown_directory_tool_is_not_auto_approved():
    candidate = ToolCandidate(
        name="Example AI", source="directory", license_known=False,
        open_source=False, local_capable=False, maintained=True,
        provenance_known=False, privacy_reviewed=False, zero_cost_path=True,
    )
    result = evaluate_candidate(candidate)
    assert result["approved"] is False
    assert "license" in result["blockers"]
    assert "provenance" in result["blockers"]
