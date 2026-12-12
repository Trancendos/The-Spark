import json

import pytest

from spark.fleet import error_codes as ec

BOOKS, _ = ec.load_playbooks("config/error-playbooks.json")


def test_the_same_error_has_the_same_code_whatever_the_variable_parts():
    a = ec.error_code("database", "database is locked (pid 4411) at /var/lib/spark/db.sqlite")
    b = ec.error_code("DATABASE", "database is locked (pid 9120) at /tmp/other/path.sqlite")
    assert a == b and a.startswith("ERR-DATABASE-") and len(a.split("-")[-1]) == 8


def test_different_errors_or_categories_have_different_codes_and_there_is_no_timestamp():
    assert ec.error_code("DATABASE", "database is locked") != ec.error_code("DATABASE", "disk image is malformed")
    assert ec.error_code("DATABASE", "x") != ec.error_code("NETWORK", "x")
    assert ec.error_code("", "x").startswith("ERR-GENERAL-")


@pytest.mark.parametrize("raw,expected", [
    ("Failed id 123e4567-e89b-12d3-a456-426614174000", "failed id <id>"),
    ("cannot open '/etc/x' for 'bob'", "cannot open <str> for <str>"),
    ("read /var/lib/spark/db failed", "read <path> failed"),
    ("code 0xDEADBEEF after 42 tries", "code <hex> after <n> tries"),
])
def test_shape_removes_variable_parts(raw, expected):
    assert ec.shape(raw) == expected


def test_seed_playbooks_load_and_every_one_has_the_human_levels():
    assert len(BOOKS) == 5 and all({"L1", "L3", "L4"} <= set(b.tiers) for b in BOOKS)


def test_the_tier_climbs_one_step_per_failed_attempt_and_stops_at_the_top():
    tiers = [ec.plan(BOOKS, "DATABASE", "database is locked", attempts=n).tier for n in range(7)]
    assert tiers == ["L0", "L1", "L2", "L3", "L4", "L4", "L4"]


def test_a_tier_a_playbook_lacks_is_skipped_not_invented():
    p = ec.plan(BOOKS, "REPOSITORY", "repository not found", attempts=0)   # no L0 defined
    assert p.tier == "L1" and p.escalates_to == "L2"


def test_automatic_only_when_autonomy_allows_and_every_step_is_marked_safe():
    for autonomy, mode in (("observe", "propose"), ("propose", "propose"), ("constrained_execute", "automatic"), ("approved_execute", "automatic")):
        assert ec.plan(BOOKS, "DATABASE", "database is locked", autonomy=autonomy).mode == mode
    assert ec.plan(BOOKS, "STORAGE", "no space left on device", autonomy="approved_execute").mode == "propose"  # step not marked safe


def test_modes_for_the_human_tiers():
    assert [ec.plan(BOOKS, "NETWORK", "connection refused", attempts=n).mode for n in (1, 3, 4)] == ["guide", "handoff", "handoff"]


def test_unmatched_errors_get_the_generic_ladder_and_say_so():
    p = ec.plan(BOOKS, "MYSTERY", "something odd")
    assert not p.matched and p.playbook_id == "generic" and p.code.startswith("ERR-MYSTERY-")
    assert ec.plan(BOOKS, "MYSTERY", "x", attempts=1).tier == "L3"


def test_bad_arguments_are_rejected():
    for kw in ({"autonomy": "yolo"}, {"attempts": -1}, {"attempts": True}, {"attempts": 1.5}):
        with pytest.raises(ValueError):
            ec.plan(BOOKS, "DATABASE", "x", **kw)


def _book(**over):
    book = {"id": "b", "category": "X", "match": "m", "title": "t", "summary": "s", "example": "m", "tiers": {"L1": [{"action": "a"}]}}
    book.update(over)
    return {"playbooks": [book]}


@pytest.mark.parametrize("data,message", [
    ({}, "non-empty 'playbooks'"),
    (_book(id=""), "playbook id"),
    (_book(match="("), "invalid match pattern"),
    (_book(tiers={}), "tiers must be"),
    (_book(example="nothing like it"), "example does not match"),
    (_book(example=""), "example"),
    (_book(tiers={"L9": [{"action": "a"}]}), "unknown tier"),
    (_book(tiers={"L1": []}), "at least one step"),
    (_book(tiers={"L1": [{"action": "a", "safe_to_automate": True}]}), "only L0 steps can be automatic"),
    (_book(tiers={"L0": [{"action": "a", "safe_to_automate": "yes"}]}), "boolean"),
    (_book(tiers={"L1": [{"action": ""}]}), "action"),
    ({"playbooks": [_book()["playbooks"][0], _book()["playbooks"][0]]}, "duplicate playbook id"),
])
def test_malformed_playbooks_are_typed_errors(data, message):
    with pytest.raises(ec.ErrorCodeError, match=message):
        ec.parse_playbooks(data)


def test_load_errors_and_support_contact(tmp_path):
    with pytest.raises(ec.ErrorCodeError, match="cannot read"):
        ec.load_playbooks(str(tmp_path / "nope.json"))
    (tmp_path / "bad.json").write_text("{")
    with pytest.raises(ec.ErrorCodeError, match="not valid JSON"):
        ec.load_playbooks(str(tmp_path / "bad.json"))
    data = _book()
    data["meta"] = {"support_contact": "help@example.invalid"}
    (tmp_path / "ok.json").write_text(json.dumps(data))
    assert ec.load_playbooks(str(tmp_path / "ok.json"))[1] == "help@example.invalid"


def test_articles_cover_every_level_in_plain_language_and_name_the_code(tmp_path):
    names = ec.write_articles(BOOKS, str(tmp_path), None)
    assert sorted(names) == sorted(f"{b.id}.md" for b in BOOKS)
    text = (tmp_path / "database-locked.md").read_text()
    for heading in ("## L0:", "## L1:", "## L2:", "## L3:", "## L4:"):
        assert heading in text
    assert "ERR-DATABASE-" in text and "support channel has not been set yet" in text and "GENERATED" in text
    assert "safe to run automatically" in text
    assert "database-locked.md" in (tmp_path / "README.md").read_text()
    assert "## L0:" not in (tmp_path / "repository-not-found.md").read_text()   # only the levels it defines


def test_support_contact_is_shown_when_set():
    assert "help@example.invalid" in ec.render_article(BOOKS[0], "ERR-X-1", "help@example.invalid")


def test_write_failures_are_typed_errors(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(ec.ErrorCodeError, match="cannot create"):
        ec.write_articles(BOOKS, str(blocker / "sub"))
    d = tmp_path / "d"
    d.mkdir()
    (d / "database-locked.md").mkdir()   # a directory where the article file should go
    with pytest.raises(ec.ErrorCodeError, match="cannot write database-locked.md"):
        ec.write_articles(BOOKS, str(d))


def test_cli(tmp_path, capsys):
    assert ec.main(["--playbooks", "config/error-playbooks.json", "--kb-dir", str(tmp_path / "kb")]) == 0
    assert "5 articles" in capsys.readouterr().out
    assert ec.main(["--playbooks", str(tmp_path / "x.json"), "--kb-dir", str(tmp_path)]) == 2


def test_the_code_in_each_article_is_the_code_a_real_error_gets_at_runtime():
    for book in BOOKS:
        assert book.pattern.search(book.example)
        assert ec.plan(BOOKS, book.category, book.example).code == ec.sample_code(book)
        assert ec.plan(BOOKS, book.category, book.example).playbook_id == book.id


def test_categories_that_share_a_truncated_prefix_still_get_different_codes():
    long_a, long_b = "VERYLONGCATEGORYNAMEA", "VERYLONGCATEGORYNAMEB"
    assert ec.error_code(long_a, "x").rsplit("-", 1)[0] == ec.error_code(long_b, "x").rsplit("-", 1)[0]
    assert ec.error_code(long_a, "x") != ec.error_code(long_b, "x")


def test_ssrf_guard_messages_select_the_target_blocked_playbook():
    import json as _json
    from spark.fleet.error_codes import parse_playbooks, plan
    books, _ = parse_playbooks(_json.load(open("config/error-playbooks.json", encoding="utf-8")))
    for reason in ("unspecified", "private", "reserved", "multicast", "loopback"):
        assert plan(books, "SECURITY", f"blocked-address:{reason}").playbook_id == "target-blocked"


def test_playbook_id_cannot_collide_with_the_index_file():
    from spark.fleet.error_codes import ErrorCodeError, parse_playbooks
    book = {"id": "README", "category": "X", "match": "x", "title": "t", "summary": "s", "example": "x", "tiers": {"L1": [{"action": "a"}]}}
    try:
        parse_playbooks({"meta": {}, "playbooks": [book]})
    except ErrorCodeError:
        return
    raise AssertionError("README id was accepted")


def test_non_alphabetic_category_is_treated_the_same_in_parse_and_plan():
    from spark.fleet.error_codes import parse_playbooks, plan
    book = {"id": "num", "category": "123", "match": "boom", "title": "t", "summary": "s", "example": "boom", "tiers": {"L1": [{"action": "a"}]}}
    books, _ = parse_playbooks({"meta": {}, "playbooks": [book]})
    assert plan(books, "123", "boom").playbook_id == "num"
