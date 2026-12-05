"""Failure injection for the I/O sites that sit inside helpers (docs/IO-SITE-REPORT.md: 'NO DIRECT HANDLER').
Each test breaks one call and asserts the public entry point raises the module's typed error, or degrades as documented."""
import json
import os
import tempfile
from pathlib import Path

import pytest

from spark.fleet import remediation as rem
from spark.fleet.remediation import AuditLog, AuditLogError, FileFlagProvider, FlagStoreError
from spark.governance import boundaries


def _boom(*_a, **_k):
    raise OSError("injected")


def _log(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    log.append({"decision": "x"})
    return log


def _tear(log):
    with log.path.open("a", encoding="utf-8") as fh:
        fh.write('{"seq": 99, "partial"')  # torn final line: the next append must rewrite the file atomically


def _flags(tmp_path):
    path = tmp_path / "flags.json"
    path.write_text(json.dumps({"flags": {"f": {"state": "ENABLED", "variants": {"on": True, "off": False}, "defaultVariant": "on"}}}))
    return FileFlagProvider(path)


# ---- AuditLog._append
def test_append_read_current_text_failure_is_typed(tmp_path, monkeypatch):
    log = _log(tmp_path)
    real = Path.read_text
    calls = {"n": 0}

    def second_read_fails(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 2:  # the first read is records(); the second is _append's comparison read
            raise OSError("injected")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", second_read_fails)
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


def test_append_exists_failure_is_typed(tmp_path, monkeypatch):
    log = _log(tmp_path)
    real = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: _boom() if self.name == "audit.jsonl" else real(self))
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


def test_append_mkstemp_failure_is_typed(tmp_path, monkeypatch):
    log = _log(tmp_path)
    _tear(log)
    monkeypatch.setattr(tempfile, "mkstemp", _boom)
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


def test_append_fsync_and_cleanup_failure_is_typed_on_the_atomic_path(tmp_path, monkeypatch):
    log = _log(tmp_path)
    _tear(log)
    monkeypatch.setattr(os, "fsync", _boom)
    monkeypatch.setattr(Path, "unlink", _boom)  # even the temp-file cleanup fails
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


def test_append_keep_mode_chmod_failure_is_typed(tmp_path, monkeypatch):
    log = _log(tmp_path)
    _tear(log)
    monkeypatch.setattr(os, "chmod", _boom)
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


def test_append_open_failure_is_typed_on_the_plain_append_path(tmp_path, monkeypatch):
    log = _log(tmp_path)
    real = Path.open

    def fail_append_mode(self, mode="r", *a, **k):
        if mode == "a":
            raise OSError("injected")
        return real(self, mode, *a, **k)

    monkeypatch.setattr(Path, "open", fail_append_mode)
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


def test_append_fsync_failure_is_typed_on_the_plain_append_path(tmp_path, monkeypatch):
    log = _log(tmp_path)
    monkeypatch.setattr(os, "fsync", _boom)
    with pytest.raises(AuditLogError):
        log.append({"decision": "y"})


# ---- _keep_mode (exists / stat) reached through the flag writer
def test_keep_mode_stat_failure_is_a_flag_store_error(tmp_path, monkeypatch):
    fp = _flags(tmp_path)
    real = Path.stat

    def stat_denied(self, *a, **k):
        if self.name == "flags.json":
            raise PermissionError("injected")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "stat", stat_denied)
    with pytest.raises(FlagStoreError):
        fp.set_flag("f", False, "t")


# ---- FileFlagProvider._write_flag
def test_write_flag_mkstemp_failure_is_a_flag_store_error(tmp_path, monkeypatch):
    fp = _flags(tmp_path)
    monkeypatch.setattr(tempfile, "mkstemp", _boom)
    with pytest.raises(FlagStoreError):
        fp.set_flag("f", False, "t")


def test_write_flag_cleanup_failure_is_a_flag_store_error_and_leaves_the_flag_unchanged(tmp_path, monkeypatch):
    fp = _flags(tmp_path)
    monkeypatch.setattr(os, "fsync", _boom)
    monkeypatch.setattr(Path, "unlink", _boom)
    with pytest.raises(FlagStoreError):
        fp.set_flag("f", False, "t")
    assert json.loads((tmp_path / "flags.json").read_text())["flags"]["f"]["defaultVariant"] == "on"


# file_lock unlock failure: covered by test_cleanup_unlock_and_chmod_failures_surface_as_typed_errors (tests/test_fleet_remediation.py)


# ---- governance.boundaries.imports_of (reported as BOUND-003, never raised)
def test_unreadable_source_is_reported_as_bound_003_not_raised(tmp_path, monkeypatch):
    (tmp_path / "spark" / "hub").mkdir(parents=True)
    (tmp_path / "spark" / "hub" / "m.py").write_text("x = 1\n")
    cfg = {"domains": {"hub": {"modules": ["spark.hub"], "may_import": []}}, "composition_root": []}
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: _boom() if self.name == "m.py" else real(self, *a, **k))
    codes = [v.code for v in boundaries.check(cfg, tmp_path)]
    assert "BOUND-003" in codes


# ---- handlers that no earlier test ran (found by the coverage cross-check in tools/io_site_report.py --coverage)
def _denied(*_a, **_k):
    raise PermissionError("denied")


def test_cve_cache_with_uninspectable_path_starts_empty(tmp_path, monkeypatch):
    from spark.fleet.cve_watch import Cache

    monkeypatch.setattr(Path, "exists", _denied)
    assert Cache(tmp_path / "cache.json").data["components"] == {}


def test_splitmap_helpers_degrade_or_exit_cleanly(tmp_path, monkeypatch):
    from spark.governance import splitmap

    monkeypatch.setattr(Path, "exists", _denied)
    assert splitmap._exists(tmp_path, "anything") is False
    monkeypatch.undo()
    with pytest.raises(SystemExit):
        splitmap.load(tmp_path / "missing.json")


def test_boundary_config_unreadable_exits_cleanly(tmp_path, monkeypatch):
    monkeypatch.setattr(boundaries, "DEFAULT_CONFIG", tmp_path / "missing.json")
    with pytest.raises(SystemExit):
        boundaries.check()


def test_hub_config_location_inspection_failure_is_typed(monkeypatch):
    from spark.services import hub_config

    monkeypatch.setattr(Path, "exists", _denied)
    with pytest.raises(hub_config.HubConfigError):
        hub_config.load_hub_config()


def test_workspace_exists_failure_is_typed(tmp_path, monkeypatch):
    from spark.services import workspace

    monkeypatch.setattr(Path, "exists", _denied)
    with pytest.raises(workspace.WorkspaceError):
        workspace._exists(tmp_path / "x")


def test_verify_read_failure_is_typed(tmp_path, monkeypatch):
    log = _log(tmp_path)
    real = Path.read_text
    calls = {"n": 0}

    def second_read_fails(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 2:  # the first read is records(); the second is verify's own snapshot read
            raise OSError("injected")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", second_read_fails)
    with pytest.raises(AuditLogError):
        log.verify()
