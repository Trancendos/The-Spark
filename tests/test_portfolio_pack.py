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


def test_ids_that_clean_to_the_same_name_get_different_packs(tmp_path):
    assert pp.slug("x/y") != pp.slug("x_y") and pp.slug("x_y") == "x_y"
    obs = [{"id": "x/y", "name": "a", "labels": {"kind": "bot"}}, {"id": "x_y", "name": "b", "labels": {"kind": "bot"}}]
    rep = make_report(tmp_path, obs)
    assert pp.main(["--report", rep, "--out", str(tmp_path / "out")]) == 0
    idx = json.load(open(tmp_path / "out" / "kb" / "INDEX.json"))["packs"]
    assert len({i["pack"] for i in idx if i["kind"] == "bot"}) == 2


def test_an_edited_draft_is_never_replaced_and_the_index_links_the_written_pack(tmp_path):
    rep = make_report(tmp_path)
    out = tmp_path / "out"
    assert pp.main(["--report", rep, "--out", str(out)]) == 0
    pack = out / "packs" / "sub_location" / "o1" / "pack.md"
    pack.write_text("human edit")
    filled = {"ecosystem": ["ECO-COST", "ECO-MODES"], "PID-CRX": ["LDS-09"]}
    rep2 = make_report(tmp_path, filled=filled)
    assert pp.main(["--report", rep2, "--out", str(out)]) == 0
    drafts = sorted(pack.parent.glob("pack.DRAFT-*.md"))
    assert len(drafts) == 1 and pack.read_text() == "human edit"
    drafts[0].write_text("edited draft")
    assert pp.main(["--report", rep2, "--out", str(out)]) == 0
    assert drafts[0].read_text() == "edited draft" and len(list(pack.parent.glob("pack.DRAFT-*.md"))) == 2
    # the index is never overwritten either: the newest one is a draft beside INDEX.json
    links = [i["pack"] for f in (out / "kb").glob("INDEX*.json") for i in json.load(open(f))["packs"] if i["entity_id"] == "o1"]
    assert any("DRAFT" in link and (out / link).is_file() for link in links)


def test_malformed_proposals_exit_2(tmp_path):
    for bad in ([None], [{"id": 3}], [{"id": "a", "status": "proposed"}]):
        f = tmp_path / "r.json"
        f.write_text(json.dumps({"proposals": bad}))
        assert pp.main(["--report", str(f), "--out", str(tmp_path / "o")]) == 2
