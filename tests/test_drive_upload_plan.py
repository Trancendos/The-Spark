import json
import tools.drive_upload_plan as dp

ROOT = "root"


def _tree(can_add=True, extra=None):
    files = [
        {"id": "p", "title": "Pillars", "mimeType": dp.FOLDER, "parentId": ROOT},
        {"id": "a", "title": "Architectural", "mimeType": dp.FOLDER, "parentId": "p"},
        {"id": "n", "title": "The Nexus", "mimeType": dp.FOLDER, "parentId": "a",
         "capabilities": {"canAddChildren": can_add}},
    ]
    return files + (extra or [])


def _setup(tmp_path, files, locs):
    f, m = tmp_path / "f.json", tmp_path / "m.json"
    f.write_text(json.dumps(files), encoding="utf-8")
    m.write_text(json.dumps({"locations": locs}), encoding="utf-8")
    prof = tmp_path / "profiles"
    prof.mkdir()
    (prof / "the-nexus.md").write_text("# The Nexus", encoding="utf-8")
    return f, m, prof


def _args(f, m, prof, out):
    return ["--files", str(f), "--master", str(m), "--root-id", ROOT,
            "--profiles", str(prof), "--out", str(out)]


LOC = {"Location / Environment": "The Nexus", "Pillar / Category": "Architectural"}


def test_plans_unique_matching_writable_folder(tmp_path):
    f, m, prof = _setup(tmp_path, _tree(), [LOC])
    out = tmp_path / "o.json"
    assert dp.main(_args(f, m, prof, out)) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert [p["folder_id"] for p in data["plan"]] == ["n"] and not data["skipped"]
    assert len(data["plan"][0]["sha256"]) == 64


def test_skips_with_reason_instead_of_guessing(tmp_path):
    other = {"Location / Environment": "Nowhere", "Pillar / Category": "Security"}
    wrong = {"Location / Environment": "The Nexus", "Pillar / Category": "Security"}
    f, m, prof = _setup(tmp_path, _tree(), [other, wrong])
    out = tmp_path / "o.json"
    assert dp.main(_args(f, m, prof, out)) == 0
    reasons = [s["reason"] for s in json.loads(out.read_text(encoding="utf-8"))["skipped"]]
    assert any("no unique" in r for r in reasons) and any("pillar mismatch" in r for r in reasons)


def test_read_only_folder_is_skipped(tmp_path):
    f, m, prof = _setup(tmp_path, _tree(can_add=False), [LOC])
    out = tmp_path / "o.json"
    assert dp.main(_args(f, m, prof, out)) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["skipped"][0]["reason"] == "folder not writable"


def test_bad_inputs_exit_2_and_write_nothing(tmp_path):
    f, m, prof = _setup(tmp_path, _tree(), [LOC])
    out = tmp_path / "o.json"
    assert dp.main(_args(tmp_path / "missing.json", m, prof, out)) == 2
    (prof / "the-nexus.md").unlink()
    assert dp.main(_args(f, m, prof, out)) == 2
    m.write_text("{x", encoding="utf-8")
    assert dp.main(_args(f, m, prof, out)) == 2
    assert not out.exists()
