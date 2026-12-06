import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("dependency_tracker", ROOT / "tools" / "dependency_tracker.py")
dt_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dt_mod)

TODAY = dt.date(2026, 12, 5)
DOC = json.loads((ROOT / "config" / "dependency-tracker.json").read_text(encoding="utf-8"))
DECLARED = dt_mod.declared_dependencies(ROOT / "pyproject.toml")


def run(doc, declared=DECLARED, today=TODAY):
    return dt_mod.validate(doc, declared, today)


def entry(doc, name):
    return next(e for e in doc["entries"] if e["name"] == name)


def test_repository_tracker_has_no_errors():
    errors, _ = run(DOC)
    assert errors == []


def test_every_declared_dependency_is_tracked():
    assert {"fastapi", "uvicorn", "pydantic", "pydantic-settings", "httpx", "sqlalchemy", "pyyaml", "pytest"} <= DECLARED


def test_undeclared_in_tracker_is_an_error():
    errors, _ = run(DOC, DECLARED | {"left-pad"})
    assert any("left-pad" in e for e in errors)


def test_paid_cost_is_an_error():
    d = copy.deepcopy(DOC)
    entry(d, "httpx")["cost"] = "paid"
    errors, _ = run(d)
    assert any("httpx" in e and "cost" in e for e in errors)


def test_disallowed_licence_is_an_error():
    d = copy.deepcopy(DOC)
    entry(d, "httpx")["licence_spdx"] = "AGPL-3.0-only"
    errors, _ = run(d)
    assert any("not on the allowed list" in e for e in errors)


def test_weak_copyleft_linked_into_the_application_is_an_error():
    d = copy.deepcopy(DOC)
    e = entry(d, "semgrep")
    e["kind"], e["integration"] = "runtime", "linked"
    errors, _ = run(d)
    assert any("weak-copyleft" in x for x in errors)


def test_weak_copyleft_security_tool_as_separate_process_is_allowed():
    errors, _ = run(DOC)
    assert not any("semgrep" in e for e in errors)


def test_stale_verification_is_an_error():
    errors, _ = run(DOC, today=TODAY + dt.timedelta(days=200))
    assert any("re-verify" in e for e in errors)


def test_missing_fallback_is_an_error():
    d = copy.deepcopy(DOC)
    entry(d, "pytest")["fallback"] = ""
    errors, _ = run(d)
    assert any("pytest" in e and "fallback" in e for e in errors)


def test_rejected_entry_needs_a_reason_and_is_not_otherwise_checked():
    d = copy.deepcopy(DOC)
    hawk = entry(d, "StackHawk HawkScan")
    assert hawk["status"] == "rejected" and hawk["cost"] == "paid"
    hawk["rejected_reason"] = ""
    errors, _ = run(d)
    assert any("rejected_reason" in e for e in errors)


def test_duplicate_ids_are_an_error():
    d = copy.deepcopy(DOC)
    d["entries"][1]["id"] = d["entries"][0]["id"]
    errors, _ = run(d)
    assert any("duplicate id" in e for e in errors)


def test_unverified_fallbacks_and_uninstalled_candidates_are_warnings_not_errors():
    errors, warnings = run(DOC)
    assert errors == [] and any("fallback" in w for w in warnings) and any("candidate" in w for w in warnings)


def test_unreadable_tracker_is_a_typed_error(tmp_path):
    bad = tmp_path / "t.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(dt_mod.TrackerError):
        dt_mod._load_json(bad)
    with pytest.raises(dt_mod.TrackerError):
        dt_mod._load_json(tmp_path / "missing.json")
    with pytest.raises(dt_mod.TrackerError):
        dt_mod.declared_dependencies(tmp_path / "missing.toml")


def test_cli_returns_2_for_an_unreadable_tracker(tmp_path):
    assert dt_mod.main(["--tracker", str(tmp_path / "missing.json")]) == 2


def test_refresh_reports_network_failure_as_a_warning(monkeypatch):
    def boom(name):
        raise OSError("offline")

    monkeypatch.setattr(dt_mod, "_pypi_licence", boom)
    notes = dt_mod.refresh_drift(DOC)
    assert notes and all("not reachable" in n for n in notes)


def test_refresh_flags_licence_drift(monkeypatch):
    monkeypatch.setattr(dt_mod, "_pypi_licence", lambda name: "gpl-3.0-only")
    assert any(n.startswith("DRIFT") for n in dt_mod.refresh_drift(DOC))


@pytest.mark.parametrize("failure", [
    "http_error", "timeout", "truncated", "bad_json", "wrong_shape",
])
def test_refresh_survives_every_network_failure_mode(monkeypatch, failure):
    import http.client
    import io
    import urllib.error
    import urllib.request

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        if failure == "http_error":
            raise urllib.error.HTTPError("https://pypi.org", 503, "unavailable", {}, None)
        if failure == "timeout":
            raise TimeoutError("slow")
        if failure == "truncated":
            raise http.client.IncompleteRead(b"par")
        if failure == "bad_json":
            return Resp(b"<html>not json")
        return Resp(b'{"info": null}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    notes = dt_mod.refresh_drift(DOC)
    assert notes and not any(n.startswith("DRIFT") for n in notes)


def test_io_check_tool_reports_unreadable_files_and_exit_codes(tmp_path):
    import subprocess
    import sys

    tool = ROOT / "tools" / "io_chain_check.py"
    missing = subprocess.run([sys.executable, "-I", str(tool), str(tmp_path / "nope.py")], capture_output=True, text=True)
    assert missing.returncode == 1 and "cannot analyse" in missing.stdout
    bad = tmp_path / "bad.py"
    bad.write_text("def f(:\n", encoding="utf-8")
    syntax = subprocess.run([sys.executable, "-I", str(tool), str(bad)], capture_output=True, text=True)
    assert syntax.returncode == 1 and "cannot analyse" in syntax.stdout
    unwrapped = tmp_path / "u.py"
    unwrapped.write_text("def f(p):\n    return open(p).read()\n", encoding="utf-8")
    result = subprocess.run([sys.executable, "-I", str(tool), str(unwrapped)], capture_output=True, text=True)
    assert result.returncode == 1 and "UNCOVERED" in result.stdout
    wrapped = tmp_path / "w.py"
    wrapped.write_text("def f(p):\n    try:\n        return open(p).read()\n    except OSError:\n        return ''\n", encoding="utf-8")
    ok = subprocess.run([sys.executable, "-I", str(tool), str(wrapped)], capture_output=True, text=True)
    assert ok.returncode == 0 and "0 uncovered" in ok.stdout


def test_tracker_with_a_non_object_entry_raises_the_typed_error(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"policy": {}, "entries": ["not-an-object"]}), encoding="utf-8")
    with pytest.raises(dt_mod.TrackerError, match="list of objects"):
        dt_mod._load_json(p)


def test_null_required_field_and_null_verified_on_are_reported_not_crashes():
    d = copy.deepcopy(DOC)
    entry(d, "httpx")["fallback"] = None
    entry(d, "httpx")["verified_on"] = None
    errors, _ = run(d)
    assert any("httpx" in e and "missing 'fallback'" in e for e in errors)
    assert any("httpx" in e and "verified_on is not an ISO date" in e for e in errors)
