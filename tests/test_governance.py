import json
import textwrap
from pathlib import Path

import pytest

from spark.governance import boundaries, splitmap

CFG = {
    "composition_root": ["spark.main"],
    "domains": {
        "core": {"modules": ["spark.core"], "may_import": []},
        "hub": {"modules": ["spark.hub"], "may_import": ["core"]},
        "avatar": {"modules": ["spark.avatar"], "may_import": []},
    },
}


def tree(tmp_path, files):
    for rel, body in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body))
    return tmp_path


def test_real_repository_has_no_boundary_violations():
    assert boundaries.check() == []


def test_cross_domain_import_is_reported(tmp_path):
    root = tree(tmp_path, {"spark/hub/a.py": "from spark.avatar import b\n", "spark/avatar/b.py": "x = 1\n"})
    got = {(v.code, v.module, v.imported) for v in boundaries.check(CFG, root)}
    assert ("BOUND-001", "spark.hub.a", "spark.avatar") in got


def test_declared_dependency_and_same_domain_are_allowed(tmp_path):
    root = tree(tmp_path, {"spark/hub/a.py": "from spark.core import c\nfrom spark.hub import z\n",
                           "spark/core/c.py": "", "spark/hub/z.py": ""})
    assert boundaries.check(CFG, root) == []


def test_submodule_import_via_from_package_is_caught(tmp_path):
    # `from spark.avatar import b` names a submodule; must not slip past a package-level check
    root = tree(tmp_path, {"spark/hub/a.py": "from spark.avatar import b\n", "spark/avatar/b.py": ""})
    assert any(v.imported.startswith("spark.avatar") for v in boundaries.check(CFG, root))


def test_relative_imports_are_resolved(tmp_path):
    root = tree(tmp_path, {"spark/hub/a.py": "from ..avatar import b\n", "spark/avatar/b.py": ""})
    assert any(v.code == "BOUND-001" for v in boundaries.check(CFG, root))


def test_composition_root_may_wire_everything(tmp_path):
    root = tree(tmp_path, {"spark/main.py": "from spark.hub import a\nfrom spark.avatar import b\n",
                           "spark/hub/a.py": "", "spark/avatar/b.py": ""})
    assert boundaries.check(CFG, root) == []


def test_module_in_no_domain_is_flagged(tmp_path):
    root = tree(tmp_path, {"spark/stray/x.py": "import os\n"})
    assert [v.code for v in boundaries.check(CFG, root)] == ["BOUND-002"]


def test_known_exception_is_honoured(tmp_path):
    root = tree(tmp_path, {"spark/hub/a.py": "from spark.avatar import b\n", "spark/avatar/b.py": ""})
    cfg = {**CFG, "known_exceptions": [{"module": "spark.hub.a", "imports": "spark.avatar"},
                                       {"module": "spark.hub.a", "imports": "spark.avatar.b"}]}
    assert boundaries.check(cfg, root) == []


def test_every_spark_module_is_assigned_a_domain():
    cfg = json.loads(boundaries.DEFAULT_CONFIG.read_text())
    for p in (boundaries.ROOT / "spark").rglob("*.py"):
        mod = boundaries.module_name(p, boundaries.ROOT)
        if mod != "spark" and mod not in cfg["composition_root"]:
            assert boundaries.domain_of(mod, cfg["domains"]), mod


# ------------------------------------------------------------------ split map
def test_shipped_split_map_is_valid():
    assert splitmap.validate(splitmap.load()) == []


def test_split_map_rejects_bad_phase_source_and_duplicates():
    data = splitmap.load()
    data["targets"]["the-hive"]["moves"].append({"path": "workers/hive-service/", "phase": "soon", "source": "guess"})
    msgs = " ".join(splitmap.validate(data))
    assert "unknown phase" in msgs and "source must be" in msgs and "listed twice" in msgs


def test_split_map_flags_missing_spark_path_and_unassigned_overlap():
    data = splitmap.load()
    data["targets"]["The-Spark"]["moves"].append({"path": "spark/nope.py", "phase": "later", "source": "proposed"})
    data["unassigned_locations"]["Oops"] = "src/mcp/"
    msgs = " ".join(splitmap.validate(data))
    assert "not found in this repository" in msgs and "also assigned" in msgs


def test_same_path_two_targets_needs_different_phases():
    data = splitmap.load()  # portal now / gate later is legitimate
    assert splitmap.validate(data) == []
    data["targets"]["Infinity-Gate"]["moves"][0]["phase"] = "now"
    assert any("same phase" in e for e in splitmap.validate(data))


def test_markdown_lists_every_target():
    data = splitmap.load()
    md = splitmap.to_markdown(data)
    assert all(f"### {t}" in md for t in data["targets"]) and md.startswith("<!-- GENERATED")


@pytest.mark.skipif(not Path("/home/user/trancendos/tranc3").exists(), reason="no Tranc3 checkout")
def test_split_map_paths_exist_in_tranc3_checkout():
    assert splitmap.validate(splitmap.load(), Path("/home/user/trancendos/tranc3")) == []


def test_router_split_preserves_every_http_operation():
    """The avatar/hub split must not add, drop or re-method any route versus the v0.5.0 archive."""
    import importlib.util

    from fastapi import FastAPI

    from spark.api.routes import router as new

    spec = importlib.util.spec_from_file_location("old_routes", boundaries.ROOT / "archive/api/routes-v0.5.0.py")
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)

    def ops(r):
        app = FastAPI()
        app.include_router(r)
        return app.openapi()["paths"]  # full per-operation schema: parameters, request bodies, responses

    # Routes deliberately added after the v0.5.0 archive. Anything else appearing or vanishing is a split bug.
    added_since_archive = {"/turings-hub/identities"}
    old_ops, new_ops = ops(old.router), ops(new)
    assert set(new_ops) - set(old_ops) == added_since_archive
    assert old_ops == {k: v for k, v in new_ops.items() if k not in added_since_archive}
    assert sum(len(v) for k, v in new_ops.items() if k not in added_since_archive) == 36


def test_unparseable_module_is_reported_not_raised(tmp_path):
    root = tree(tmp_path, {"spark/hub/bad.py": "def (:\n"})
    assert [v.code for v in boundaries.check(CFG, root)] == ["BOUND-003"]


def test_explicit_empty_provider_list_yields_no_routes():
    from spark.services.model_router import RouteRequest, rank_routes

    assert rank_routes(RouteRequest(), providers=[]) == []
