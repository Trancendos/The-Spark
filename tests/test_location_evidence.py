import json
import os

import pytest

from tools import location_evidence as le

CATALOGUE = """# cat
| # | Location | PID | Pillar | Prime | Lead | Status | Code path | What |
|---|---|---|---|---|---|---|---|---|
| 1 | **Queue Hub** | PID-QUE | Arch | X | Q | ok | `workers/queue-service/` | purpose |
| 2 | **Ice Box** | PID-ICE | Sec | X | N | ok | `workers/ice-box-service/` | purpose |
| 3 | **Ghost** | PID-GHO | Sec | X | N | ok | `workers/ghost/` | purpose |
| 4 | **Web Front** | PID-WEB | UX | X | N | ok | `web/` | purpose |
| 5 | **Infra Only** | PID-INF | Dev | X | N | ok | `deploy/forgejo/` | purpose |
"""
COMPOSE = """services:
  queue-service:
    build: ./workers/queue-service
  ice-box-service:
    image: nginx
  ipfs:
    volumes:
      - ./web/cache:/data
  vault:
    build:
      context: .
      dockerfile: deploy/forgejo/Dockerfile
volumes:
  data: {}
"""


def make(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return tmp_path


@pytest.fixture
def tree(tmp_path):
    big = "x = 1\n" * 400
    return make(tmp_path / "repo", {
        "docker-compose.production.yml": COMPOSE,
        "workers/queue-service/worker.py": big,
        "workers/queue-service/a.py": big,
        "workers/queue-service/b.py": big,
        "workers/queue-service/Dockerfile": "FROM x",
        "workers/ice-box-service/worker.py": "y = 1\n",
        "web/app.tsx": "export {}\n",
        "web/cache/data.txt": "x",
        "deploy/forgejo/Dockerfile": "FROM y",
        "tests/test_queue_service.py": "def test_a(): pass\n",
        "tests/test_ice_box.py": "def test_a(): pass\n",
        "tests/test_misc.py": "from workers.queue_service import worker  # dotted import\n",
        "tests/test_web_things.py": "web/ is mentioned here and in deploy/ too\n",
    })


def measured(tmp_path, tree):
    cat = tmp_path / "cat.md"
    cat.write_text(CATALOGUE, encoding="utf-8")
    return {r.pid: r for r in le.measure_all(str(cat), str(tree), ["docker-compose.production.yml"])}


def test_parse_reads_rows_and_strips_trailing_slashes():
    rows = le.parse_catalogue(CATALOGUE)
    assert [r.pid for r in rows] == ["PID-QUE", "PID-ICE", "PID-GHO", "PID-WEB", "PID-INF"]
    assert rows[0].paths == ["workers/queue-service"] and rows[0].name == "Queue Hub"
    assert rows[0].status == "ok"  # column 7 (Status), not column 6 (Lead AI)


def test_catalogue_without_rows_or_with_short_rows_is_an_error():
    with pytest.raises(le.EvidenceError, match="no Location rows"):
        le.parse_catalogue("# nothing")
    with pytest.raises(le.EvidenceError, match="expected at least 8"):
        le.parse_catalogue("| 1 | a | b |\n")


def test_missing_path_is_reported_missing_not_skipped(tmp_path, tree):
    r = measured(tmp_path, tree)["PID-GHO"]
    assert (r.exists, r.kind, r.suggest["code_exists"]) == (False, "missing", 0.0)


def test_stub_versus_real_code(tmp_path, tree):
    r = measured(tmp_path, tree)
    assert r["PID-QUE"].suggest["code_exists"] == 1.0 and r["PID-QUE"].code_files == 3 and r["PID-QUE"].dockerfile
    assert r["PID-ICE"].suggest["code_exists"] == 0.5  # one tiny file


def test_a_single_file_service_of_real_size_is_not_a_stub(tmp_path):
    repo = make(tmp_path / "r", {"docker-compose.production.yml": "services:\n  x:\n    image: y\n", "workers/cryptex/worker.py": "a = 1\n" * 400})
    cat = tmp_path / "c.md"
    cat.write_text(MINI, encoding="utf-8")
    rows = {r.pid: r for r in le.measure_all(str(cat), str(repo), ["docker-compose.production.yml"])}
    assert rows["PID-CRX"].code_files == 1 and rows["PID-CRX"].suggest["code_exists"] == 1.0


def test_deployment_and_tests_are_not_scored_where_they_cannot_be_attributed(tmp_path, tree):
    r = measured(tmp_path, tree)
    assert r["PID-WEB"].suggest["deployed"] is None and r["PID-WEB"].suggest["tests_exist"] is None   # shared dir
    assert r["PID-INF"].suggest["deployed"] is None                                                   # shared dir (deploy/...)
    assert r["PID-QUE"].suggest["deployed"] == 0.5 and r["PID-GHO"].suggest["deployed"] == 0.0     # known / missing


def test_code_under_src_runs_in_the_backend_so_its_deployment_is_not_scored(tmp_path):
    cat = tmp_path / "c.md"
    cat.write_text("| 1 | **Town** | PID-TWH | A | X | N | ok | `src/townhall/` | p |\n", encoding="utf-8")
    repo = make(tmp_path / "r", {"docker-compose.production.yml": "services:\n  x:\n    image: y\n", "src/townhall/a.py": "a = 1\n" * 400})
    r = le.measure_all(str(cat), str(repo), ["docker-compose.production.yml"])[0]
    assert r.suggest["deployed"] is None and r.suggest["code_exists"] == 1.0


def test_compose_service_counts_only_when_its_build_points_at_the_path(tmp_path, tree):
    r = measured(tmp_path, tree)
    assert r["PID-QUE"].compose == ["queue-service"]
    assert r["PID-ICE"].compose == ["ice-box-service"]   # name equals directory (stripped of nothing), no build line needed
    assert r["PID-WEB"].compose == []                    # ipfs merely mentions ./web/cache in a volume
    assert r["PID-INF"].compose == ["vault"]             # its build dockerfile points into deploy/forgejo


def test_tests_are_found_by_name_by_dotted_import_and_with_service_suffix_stripped(tmp_path, tree):
    r = measured(tmp_path, tree)
    assert r["PID-QUE"].repo_tests == ["tests/test_misc.py", "tests/test_queue_service.py"]
    assert r["PID-ICE"].repo_tests == ["tests/test_ice_box.py"]
    assert r["PID-QUE"].suggest["tests_exist"] == 0.5


def test_generic_shared_directories_get_no_attributed_tests(tmp_path, tree):
    r = measured(tmp_path, tree)
    assert r["PID-WEB"].repo_tests == [] and r["PID-INF"].repo_tests == []


def test_config_only_path_is_labelled_not_called_code(tmp_path, tree):
    r = measured(tmp_path, tree)["PID-INF"]
    assert r.kind == "config-only" and r.code_files == 0 and r.suggest["code_exists"] == 0.5


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read everything")
def test_unreadable_files_are_counted_not_hidden(tmp_path, tree):
    bad = tree / "workers/queue-service/a.py"
    bad.chmod(0)
    try:
        r = measured(tmp_path, tree)["PID-QUE"]
    finally:
        bad.chmod(0o644)
    assert r.unreadable == 1 and r.code_files == 2


def test_unreadable_file_is_counted_by_forcing_the_read_to_fail(tmp_path, tree, monkeypatch):
    real = le._read
    monkeypatch.setattr(le, "_read", lambda p: None if p.endswith("a.py") else real(p))
    r = measured(tmp_path, tree)["PID-QUE"]
    assert r.unreadable == 1 and r.code_files == 2


def test_read_returns_none_for_a_missing_file(tmp_path):
    assert le._read(str(tmp_path / "nope")) is None


def test_missing_catalogue_checkout_or_compose_are_typed_errors(tmp_path, tree):
    cat = tmp_path / "cat.md"
    cat.write_text(CATALOGUE, encoding="utf-8")
    with pytest.raises(le.EvidenceError, match="cannot read catalogue"):
        le.measure_all(str(tmp_path / "nope.md"), str(tree), [])
    with pytest.raises(le.EvidenceError, match="checkout not found"):
        le.measure_all(str(cat), str(tmp_path / "nope"), [])
    with pytest.raises(le.EvidenceError, match="cannot read compose file"):
        le.measure_all(str(cat), str(tree), ["missing.yml"])


def test_cli_writes_json_and_markdown_and_returns_zero(tmp_path, tree, capsys):
    cat = tmp_path / "cat.md"
    cat.write_text(CATALOGUE, encoding="utf-8")
    out_json, out_md = tmp_path / "e.json", tmp_path / "e.md"
    code = le.main(["--catalogue", str(cat), "--root", str(tree), "--json", str(out_json), "--md", str(out_md)])
    assert code == 0 and "5 Locations" in capsys.readouterr().out
    data = json.loads(out_json.read_text())
    assert data[0]["pid"] == "PID-QUE" and "GENERATED" in out_md.read_text()


def test_cli_reports_errors_with_exit_code_2(tmp_path, capsys):
    assert le.main(["--catalogue", str(tmp_path / "x.md"), "--root", str(tmp_path)]) == 2
    assert "cannot read catalogue" in capsys.readouterr().err


def test_write_failure_is_a_typed_error(tmp_path):
    with pytest.raises(le.EvidenceError, match="cannot write"):
        le._write(str(tmp_path / "no-dir" / "x.json"), "{}")


def test_unlistable_directory_is_counted_not_treated_as_empty(tmp_path, tree, monkeypatch):
    def fake_walk(base, onerror=None, **_):
        onerror(PermissionError("denied"))  # what os.walk does for a directory it cannot list
        yield base, [], []

    monkeypatch.setattr(le.os, "walk", fake_walk)
    r = measured(tmp_path, tree)["PID-QUE"]
    assert r.unreadable == 1 and r.exists and r.code_files == 0


MINI = """| 1 | **Web Front** | PID-WEB | UX | X | N | ok | `web/` | p |
| 2 | **Cryptex** | PID-CRX | Sec | X | N | ok | `workers/cryptex/` | p |
"""


def test_service_named_like_a_generic_directory_is_not_attributed_by_name_alone(tmp_path):
    repo = make(tmp_path / "r", {
        "docker-compose.production.yml": "services:\n  web:\n    image: nginx\n",
        "web/app.tsx": "export {}\n",
    })
    cat = tmp_path / "c.md"
    cat.write_text(MINI, encoding="utf-8")
    rows = {r.pid: r for r in le.measure_all(str(cat), str(repo), ["docker-compose.production.yml"])}
    assert rows["PID-WEB"].compose == []


def test_a_test_that_names_the_module_only_as_a_quoted_string_is_found(tmp_path):
    repo = make(tmp_path / "r", {
        "docker-compose.production.yml": "services:\n  x:\n    image: y\n",
        "workers/cryptex/worker.py": "a = 1\n",
        "tests/test_loader.py": 'def test_it():\n    load_worker("cryptex")\n',
        "tests/test_unrelated.py": "def test_it():\n    assert True\n",
    })
    cat = tmp_path / "c.md"
    cat.write_text(MINI, encoding="utf-8")
    rows = {r.pid: r for r in le.measure_all(str(cat), str(repo), ["docker-compose.production.yml"])}
    assert rows["PID-CRX"].repo_tests == ["tests/test_loader.py"]


def test_shared_directories_are_marked_not_counted_as_untested(tmp_path, tree):
    r = measured(tmp_path, tree)
    assert r["PID-WEB"].shared and r["PID-INF"].shared and not r["PID-QUE"].shared


def test_other_compose_services_are_recorded_but_do_not_earn_deployed_credit(tmp_path):
    repo = make(tmp_path / "r", {
        "docker-compose.production.yml": "services:\n  other:\n    image: y\n",
        "docker-compose.other.yml": "services:\n  cryptex:\n    build: ./workers/cryptex\n",
        "workers/cryptex/worker.py": "a = 1\n",
    })
    cat = tmp_path / "c.md"
    cat.write_text(MINI, encoding="utf-8")
    rows = {r.pid: r for r in le.measure_all(str(cat), str(repo), ["docker-compose.production.yml"], ["docker-compose.other.yml"])}
    assert rows["PID-CRX"].compose == [] and rows["PID-CRX"].compose_other == ["cryptex"]
    assert rows["PID-CRX"].suggest["deployed"] == 0.0


def test_missing_other_compose_file_is_a_typed_error(tmp_path, tree):
    cat = tmp_path / "cat.md"
    cat.write_text(CATALOGUE, encoding="utf-8")
    with pytest.raises(le.EvidenceError, match="cannot read compose file: nope.yml"):
        le.measure_all(str(cat), str(tree), ["docker-compose.production.yml"], ["nope.yml"])
