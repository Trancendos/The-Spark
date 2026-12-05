from spark.services.ecosystems import detect_ecosystems


def test_detect_node_and_maven(tmp_path):
    (tmp_path / "package.json").write_text("{}")
    (tmp_path / "package-lock.json").write_text("{}")
    (tmp_path / "pom.xml").write_text("<project/>")
    found = detect_ecosystems(tmp_path)
    managers = {x["manager"] for x in found}
    assert "npm" in managers
    assert "maven" in managers
    npm = next(x for x in found if x["manager"] == "npm")
    assert npm["lockfile"] == "package-lock.json"
