import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import entity_resolve as er  # noqa: E402
import portfolio_pack as pp  # noqa: E402

FW = er.load_json("config/entity-frameworks.json")
RULES = er.load_json("config/entity-discovery-rules.json")
REG = {"entities": [{"id": "PID-CRX", "type": "location", "name": "The Cryptex", "pillar": "Security"}]}


def make_report(tmp_path, obs=None, filled=None):
    obs = obs or [{"id": "o1", "name": "scanner-ui", "parent": "PID-CRX", "labels": {"sections": ["SUB-IDENT"]}},
                  {"id": "o2", "name": "mystery"}]
    props = er.resolve(obs, FW, RULES, REG, filled or {"ecosystem": ["ECO-COST"], "PID-CRX": ["LDS-09"]})
    p = tmp_path / "report.json"
    p.write_text(json.dumps({"proposals": props}))
    return str(p)


def test_pack_statuses_and_kb_cross_links(tmp_path, capsys):
    rep = make_report(tmp_path)
    assert pp.main(["--report", rep, "--out", str(tmp_path / "out")]) == 0
    out = tmp_path / "out"
    md = (out / "packs" / "sub_location" / "o1" / "pack.md").read_text()
    assert "Inherited from PID-CRX:LDS-09" in md and "TO CONFIRM" in md
    idx = json.load(open(out / "kb" / "INDEX.json"))
    by = {i["entity_id"]: i for i in idx["packs"]}
    assert by["o1"]["parent"] == "PID-CRX" and "o1" in by["PID-CRX"]["children"]
    assert idx["unclassified"] == ["o2"] and "o2" not in by
    assert 0 < by["o1"]["completeness"] < 1
    assert "pack_id" in json.load(open(out / "packs" / "sub_location" / "o1" / "PACK.json"))


def test_rerun_never_overwrites_and_writes_a_draft_when_text_changes(tmp_path):
    rep = make_report(tmp_path)
    out = str(tmp_path / "out")
    pp.main(["--report", rep, "--out", out])
    page = tmp_path / "out" / "packs" / "sub_location" / "o1" / "pack.md"
    page.write_text(page.read_text() + "\nHUMAN EDIT")
    assert pp.main(["--report", rep, "--out", out]) == 0
    assert "HUMAN EDIT" in page.read_text()
    assert [n for n in os.listdir(page.parent) if "DRAFT" in n]


def test_content_dir_fills_a_filled_section_and_ids_cannot_escape(tmp_path):
    rep = make_report(tmp_path)
    cdir = tmp_path / "content" / "o1"
    cdir.mkdir(parents=True)
    (cdir / "SUB-IDENT.md").write_text("Scanner UI inside The Cryptex.")
    assert pp.main(["--report", rep, "--out", str(tmp_path / "out"), "--content", str(tmp_path / "content")]) == 0
    assert "Scanner UI inside" in (tmp_path / "out" / "packs" / "sub_location" / "o1" / "pack.md").read_text()
    assert "/" not in pp.slug("../../etc") and not pp.slug("../../etc").startswith(".")
    try:
        pp.slug("..")
    except ValueError:
        pass
    else:
        raise AssertionError("'..' must be rejected")


def test_bad_report_exits_2(tmp_path):
    bad = tmp_path / "b.json"
    bad.write_text("[]")
    assert pp.main(["--report", str(bad), "--out", str(tmp_path / "o")]) == 2
