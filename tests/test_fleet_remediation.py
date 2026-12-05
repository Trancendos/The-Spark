import json

import pytest

from spark.fleet.remediation import (
    Approval, AuditLog, AuditLogError, FileFlagProvider, FlagChange, MemoryFlagProvider, Policy,
    PrometheusSignalProvider, RemediationEngine, Signal, is_degraded,
)

NOW = 10_000.0
BAD = Signal("notifications", error_rate=0.20, samples=500, baseline_error_rate=0.01)


def engine(tmp_path, flags=None, policy=Policy(), provider=None):
    provider = provider or MemoryFlagProvider(flags or {"new-checkout": True, "old-flag": True})
    return RemediationEngine(provider, AuditLog(tmp_path / "audit.jsonl", clock=lambda: NOW), policy, clock=lambda: NOW), provider


def change(key="new-checkout", ago=60, **kw):
    return FlagChange(key, NOW - ago, **kw)


def test_degradation_needs_floor_multiplier_and_samples():
    p = Policy()
    assert is_degraded(BAD, p)
    assert not is_degraded(Signal("s", 0.20, 10, 0.01), p)  # thin data
    assert not is_degraded(Signal("s", 0.04, 500, 0.0), p)  # under the absolute floor
    assert not is_degraded(Signal("s", 0.10, 500, 0.08), p)  # already noisy: < 3x baseline


def test_healthy_signal_does_nothing(tmp_path):
    e, flags = engine(tmp_path)
    [d] = e.evaluate(Signal("s", 0.0, 500), [change()], autonomy="approved_execute")
    assert d.kind == "healthy" and flags.flags["new-checkout"] is True


def test_propose_and_observe_never_change_flags(tmp_path):
    for level, kind in (("propose", "proposal"), ("observe", "observed")):
        e, flags = engine(tmp_path / level)
        [d] = e.evaluate(BAD, [change()], autonomy=level)
        assert d.kind == kind and flags.flags["new-checkout"] is True


def test_constrained_execute_only_touches_allow_listed_flags(tmp_path):
    e, flags = engine(tmp_path, policy=Policy(auto_disable_allowlist=("old-flag",)))
    [d] = e.evaluate(BAD, [change("new-checkout")], autonomy="constrained_execute")
    assert d.kind == "proposal" and "allow-list" in d.reason and flags.flags["new-checkout"] is True
    [d] = e.evaluate(BAD, [change("old-flag")], autonomy="constrained_execute")
    assert d.kind == "executed" and flags.flags["old-flag"] is False


def test_approved_execute_needs_valid_unexpired_matching_approval(tmp_path):
    cases = {
        "none": (),
        "expired": (Approval("ana", "new-checkout", NOW - 1),),
        "wrong-flag": (Approval("ana", "other", NOW + 600),),
        "blank-approver": (Approval("  ", "new-checkout", NOW + 600),),
    }
    for name, approvals in cases.items():
        e, flags = engine(tmp_path / name)
        [d] = e.evaluate(BAD, [change()], autonomy="approved_execute", approvals=approvals)
        assert d.kind == "proposal" and flags.flags["new-checkout"] is True, name
    e, flags = engine(tmp_path / "ok")
    [d] = e.evaluate(BAD, [change()], autonomy="approved_execute", approvals=(Approval("ana", "new-checkout", NOW + 600),))
    assert d.kind == "executed" and flags.flags["new-checkout"] is False


def test_only_the_newest_suspect_is_acted_on(tmp_path):
    e, flags = engine(tmp_path, policy=Policy(auto_disable_allowlist=("new-checkout", "old-flag")))
    ds = e.evaluate(BAD, [change("old-flag", ago=300), change("new-checkout", ago=30)], autonomy="constrained_execute")
    assert [(d.flag_key, d.kind) for d in ds] == [("new-checkout", "executed"), ("old-flag", "proposal")]
    assert flags.flags == {"new-checkout": False, "old-flag": True}


def test_uncorrelated_changes_are_ignored(tmp_path):
    e, flags = engine(tmp_path, policy=Policy(auto_disable_allowlist=("new-checkout",)))
    stale = change(ago=5000)  # outside the correlation window
    wrong_service = change(affects=("payments",))
    wrong_env = change(environment="staging")
    future = change(ago=-30)  # recorded as changing AFTER the spike
    for c in (stale, wrong_service, wrong_env, future):
        [d] = e.evaluate(BAD, [c], autonomy="constrained_execute")
        assert d.kind == "observed" and flags.flags["new-checkout"] is True


def test_cooldown_and_hourly_cap(tmp_path):
    pol = Policy(auto_disable_allowlist=("new-checkout", "old-flag"), max_executions_per_hour=1)
    e, flags = engine(tmp_path, policy=pol)
    assert e.evaluate(BAD, [change("new-checkout")], autonomy="constrained_execute")[0].kind == "executed"
    flags.flags["new-checkout"] = True  # someone re-enabled it
    assert e.evaluate(BAD, [change("new-checkout")], autonomy="constrained_execute")[0].kind == "suppressed"  # cooldown
    assert e.evaluate(BAD, [change("old-flag")], autonomy="constrained_execute")[0].kind == "blocked"  # cap


def test_postcondition_failure_is_reported_and_stops_the_cascade(tmp_path):
    class Stuck(MemoryFlagProvider):
        def set_flag(self, key, enabled, reason):
            pass  # silently ignores the write

    e, _ = engine(tmp_path, provider=Stuck({"new-checkout": True, "old-flag": True}), policy=Policy(auto_disable_allowlist=("new-checkout", "old-flag")))
    ds = e.evaluate(BAD, [change("new-checkout", ago=10), change("old-flag", ago=20)], autonomy="constrained_execute")
    assert ds[0].kind == "failed" and "post-condition" in ds[0].reason
    assert ds[1].kind == "proposal"  # older suspect was NOT attempted


def test_provider_exception_is_recorded_not_raised(tmp_path):
    class Boom(MemoryFlagProvider):
        def set_flag(self, key, enabled, reason):
            raise ConnectionError("down")

    e, _ = engine(tmp_path, provider=Boom({"new-checkout": True}), policy=Policy(auto_disable_allowlist=("new-checkout",)))
    [d] = e.evaluate(BAD, [change()], autonomy="constrained_execute")
    assert d.kind == "failed" and "ConnectionError" in d.reason


def test_already_disabled_flag_is_a_noop(tmp_path):
    e, _ = engine(tmp_path, flags={"new-checkout": False})
    [d] = e.evaluate(BAD, [change()], autonomy="constrained_execute")
    assert d.kind == "suppressed"


def test_unknown_autonomy_rejected(tmp_path):
    e, _ = engine(tmp_path)
    with pytest.raises(ValueError):
        e.evaluate(BAD, [], autonomy="yolo")


def test_audit_chain_detects_tampering(tmp_path):
    e, _ = engine(tmp_path)
    for _ in range(3):
        e.evaluate(BAD, [change()], autonomy="propose")
    log = AuditLog(tmp_path / "audit.jsonl")
    assert log.verify() == (True, None)
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    rec = json.loads(lines[1])
    rec["reason"] = "edited after the fact"
    lines[1] = json.dumps(rec, sort_keys=True)
    (tmp_path / "audit.jsonl").write_text("\n".join(lines) + "\n")
    assert log.verify() == (False, 1)
    lines.pop(0)  # deleting a record also breaks the chain
    (tmp_path / "audit.jsonl").write_text("\n".join(lines) + "\n")
    assert log.verify()[0] is False


def test_file_provider_round_trip_in_flagd_format(tmp_path):
    path = tmp_path / "flags.json"
    path.write_text(json.dumps({"flags": {"new-checkout": {"state": "ENABLED", "variants": {"on": True, "off": False}, "defaultVariant": "on"}}}))
    fp = FileFlagProvider(path)
    assert fp.get_flag("new-checkout").enabled is True
    fp.set_flag("new-checkout", False, "test")
    assert FileFlagProvider(path).get_flag("new-checkout").enabled is False
    assert json.loads(path.read_text())["flags"]["new-checkout"]["defaultVariant"] == "off"
    assert not list(tmp_path.glob(".flags-*"))  # no temp litter
    with pytest.raises(KeyError):
        fp.get_flag("missing")


def test_end_to_end_with_file_provider_and_audit(tmp_path):
    path = tmp_path / "flags.json"
    path.write_text(json.dumps({"flags": {"new-checkout": {"state": "ENABLED", "variants": {"on": True, "off": False}, "defaultVariant": "on"}}}))
    e, _ = engine(tmp_path, provider=FileFlagProvider(path), policy=Policy(auto_disable_allowlist=("new-checkout",)))
    [d] = e.evaluate(BAD, [change(changed_by="ci-bot")], autonomy="constrained_execute")
    assert d.kind == "executed" and FileFlagProvider(path).get_flag("new-checkout").enabled is False
    rec = AuditLog(tmp_path / "audit.jsonl").records()[-1]
    assert rec["decision"] == "executed" and rec["autonomy"] == "constrained_execute"


def test_prometheus_signal_provider_builds_signal_from_http_api():
    def http_get(url):
        assert "/api/v1/query?" in url
        if "increase" in url:
            val = "400"
        elif "5.." in url:  # error-rate numerator
            val = "2" if "1h" in url else "10"
        else:  # total
            val = "20" if "1h" in url else "50"
        return {"status": "success", "data": {"result": [{"value": [0, val]}]}}

    s = PrometheusSignalProvider("http://prom:9090/", http_get).get_signal("notifications")
    assert s.error_rate == pytest.approx(0.2) and s.baseline_error_rate == pytest.approx(0.1) and s.samples == 400


def test_prometheus_failure_raises():
    with pytest.raises(RuntimeError):
        PrometheusSignalProvider("http://p", lambda u: {"status": "error"}).get_signal("x")


def test_only_newest_suspect_may_act_even_if_it_is_blocked_or_unlisted(tmp_path):
    # newest flag is NOT allow-listed (proposal); the older one IS allow-listed and must still not be executed
    e, flags = engine(tmp_path, policy=Policy(auto_disable_allowlist=("old-flag",)))
    ds = e.evaluate(BAD, [change("old-flag", ago=300), change("new-checkout", ago=30)], autonomy="constrained_execute")
    assert [(d.flag_key, d.kind) for d in ds] == [("new-checkout", "proposal"), ("old-flag", "proposal")]
    assert flags.flags["old-flag"] is True


def test_changes_after_the_observation_time_are_not_suspects(tmp_path):
    e, flags = engine(tmp_path, policy=Policy(auto_disable_allowlist=("new-checkout",)))
    late = Signal("notifications", 0.2, 500, 0.01, observed_at=NOW - 1000)
    [d] = e.evaluate(late, [change(ago=100)], autonomy="constrained_execute")  # change at NOW-100, spike at NOW-1000
    assert d.kind == "observed" and flags.flags["new-checkout"] is True


def test_unreadable_flag_is_recorded_as_failed_not_raised(tmp_path):
    e, _ = engine(tmp_path, flags={"other": True})
    [d] = e.evaluate(BAD, [change("missing-flag")], autonomy="propose")
    assert d.kind == "failed" and "cannot read flag" in d.reason
    assert AuditLog(tmp_path / "audit.jsonl").records()[-1]["decision"] == "failed"


def test_torn_final_audit_line_is_recovered_and_chain_stays_valid(tmp_path):
    e, _ = engine(tmp_path)
    e.evaluate(BAD, [change()], autonomy="propose")
    log = tmp_path / "audit.jsonl"
    log.write_text(log.read_text() + '{"seq": 1, "tru')  # crash mid-append
    e.evaluate(BAD, [change()], autonomy="propose")
    assert AuditLog(log).verify() == (True, None) and len(AuditLog(log).records()) == 2


def test_verify_reports_a_torn_tail_but_append_recovers(tmp_path):
    e, _ = engine(tmp_path)
    e.evaluate(BAD, [change()], autonomy="propose")
    log = tmp_path / "audit.jsonl"
    log.write_text(log.read_text() + '{"seq": 1, "tru')
    assert AuditLog(log).verify() == (False, 1)
    e.evaluate(BAD, [change()], autonomy="propose")
    assert AuditLog(log).verify() == (True, None)
    assert not list(tmp_path.glob(".audit-*"))


def test_failed_audit_replace_leaves_log_untouched_and_no_temp_file(tmp_path, monkeypatch):
    e, _ = engine(tmp_path)
    e.evaluate(BAD, [change()], autonomy="propose")
    log = tmp_path / "audit.jsonl"
    log.write_text(log.read_text() + '{"torn')
    before = log.read_text()

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(AuditLogError):
        AuditLog(log).append({"decision": "x"})
    assert log.read_text() == before and not list(tmp_path.glob(".audit-*"))


def test_applied_but_unreadable_change_counts_toward_the_hourly_cap(tmp_path):
    class WriteOnly(MemoryFlagProvider):
        def get_flag(self, key):
            if self.flags[key] is False:
                raise ConnectionError("read-back down")
            return super().get_flag(key)

    pol = Policy(auto_disable_allowlist=("new-checkout", "old-flag"), max_executions_per_hour=1)
    e, flags = engine(tmp_path, provider=WriteOnly({"new-checkout": True, "old-flag": True}), policy=pol)
    [d] = e.evaluate(BAD, [change("new-checkout")], autonomy="constrained_execute")
    assert d.kind == "applied_unverified" and flags.flags["new-checkout"] is False
    [d2] = e.evaluate(BAD, [change("old-flag")], autonomy="constrained_execute")
    assert d2.kind == "blocked"  # the cap saw the earlier, unverified change


def test_path_lock_registry_forgets_unused_paths(tmp_path):
    import gc

    from spark.fleet import remediation

    for i in range(50):
        with remediation.file_lock(tmp_path / f"audit-{i}.jsonl"):
            pass
    gc.collect()
    assert len(remediation._THREAD_LOCKS) == 0  # previously grew by one entry per temporary audit path


def test_torn_tail_repair_keeps_file_permissions(tmp_path):
    import os

    from spark.fleet.remediation import AuditLog

    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.append({"decision": "observed"})
    os.chmod(path, 0o640)
    with path.open("a") as fh:
        fh.write('{"torn": ')  # simulate a crash mid-append
    log.append({"decision": "observed"})
    assert (path.stat().st_mode & 0o777) == 0o640
    assert log.verify() == (True, None)


def test_flag_file_unreadable_or_malformed_raises_flag_store_error(tmp_path):
    from spark.fleet.remediation import FileFlagProvider, FlagStoreError

    with pytest.raises(FlagStoreError):
        FileFlagProvider(tmp_path / "nope.json").get_flag("x")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(FlagStoreError):
        FileFlagProvider(bad).get_flag("x")
    wrong = tmp_path / "wrong.json"
    wrong.write_text("[]", encoding="utf-8")
    with pytest.raises(FlagStoreError):
        FileFlagProvider(wrong).get_flag("x")


def test_audit_write_failure_prevents_the_flag_change(tmp_path, monkeypatch):
    """If the audit log cannot be written the engine must not flip the flag (write-ahead intent record)."""
    from spark.fleet import remediation as r

    flags = r.MemoryFlagProvider({"f": True})
    audit = r.AuditLog(tmp_path / "audit.jsonl")
    engine = r.RemediationEngine.__new__(r.RemediationEngine)
    engine.flags, engine.audit = flags, audit

    def boom(body):
        raise OSError("disk full")

    monkeypatch.setattr(audit, "append", boom)
    change = r.FlagChange(flag_key="f", changed_by="x", changed_at=0.0)
    signal = r.Signal(service="svc", error_rate=0.9, baseline_error_rate=0.0, samples=1000, observed_at=0.0)
    decision = engine._execute(change, signal, "constrained_execute", {})
    assert decision.kind == "failed" and "audit log unavailable" in decision.reason
    assert flags.get_flag("f").enabled is True


def test_audit_log_read_and_lock_failures_are_typed(tmp_path, monkeypatch):
    from spark.fleet import remediation as r

    log = r.AuditLog(tmp_path / "a.jsonl")
    log.append({"decision": "observed", "flag_key": "f"})
    (tmp_path / "a.jsonl").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(r.AuditLogError):
        log.records()
    real_open = open

    def deny(path, *a, **k):
        if str(path).endswith(".lock"):
            raise PermissionError("denied")
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", deny)
    with pytest.raises(r.AuditLogError):
        r.AuditLog(tmp_path / "b.jsonl").append({"decision": "observed", "flag_key": "f"})


def test_audit_failure_after_the_change_leaves_an_attempting_record(tmp_path, monkeypatch):
    """The flag change happened but the closing record cannot be written: the write-ahead record is the trail."""
    from spark.fleet import remediation as r

    flags = r.MemoryFlagProvider({"f": True})
    audit = r.AuditLog(tmp_path / "audit.jsonl")
    engine = r.RemediationEngine.__new__(r.RemediationEngine)
    engine.flags, engine.audit = flags, audit
    real_append = audit.append
    calls = {"n": 0}

    def flaky(body):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disk full")
        return real_append(body)

    monkeypatch.setattr(audit, "append", flaky)
    change = r.FlagChange(flag_key="f", changed_by="x", changed_at=0.0)
    signal = r.Signal(service="svc", error_rate=0.9, baseline_error_rate=0.0, samples=1000, observed_at=0.0)
    with pytest.raises(OSError):
        engine._execute(change, signal, "constrained_execute", {})
    assert flags.get_flag("f").enabled is False
    assert [x["decision"] for x in audit.records()] == ["attempting"]


def test_audit_append_and_verify_wrap_file_system_errors(tmp_path, monkeypatch):
    from spark.fleet import remediation as r

    log = r.AuditLog(tmp_path / "a.jsonl")
    log.append({"decision": "observed", "flag_key": "f"})
    real_fsync = r.os.fsync

    def bad_fsync(fd):
        raise OSError("io error")

    monkeypatch.setattr(r.os, "fsync", bad_fsync)
    with pytest.raises(r.AuditLogError):
        log.append({"decision": "observed", "flag_key": "g"})
    monkeypatch.setattr(r.os, "fsync", real_fsync)
    (tmp_path / "a.jsonl").write_bytes(b"\xff\xfe")
    with pytest.raises(r.AuditLogError):
        log.verify()


def test_mkdir_and_flag_write_failures_are_typed(tmp_path, monkeypatch):
    from spark.fleet import remediation as r

    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(r.AuditLogError):
        r.AuditLog(blocker / "sub" / "a.jsonl")
    flags = tmp_path / "flags.json"
    flags.write_text('{"flags": {"f": {"state": "ENABLED", "defaultVariant": "on"}}}', encoding="utf-8")
    monkeypatch.setattr(r.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    with pytest.raises(r.FlagStoreError):
        r.FileFlagProvider(flags).set_flag("f", False, "test")
    assert not list(tmp_path.glob(".flags-*"))


def test_cleanup_unlock_and_chmod_failures_surface_as_typed_errors(tmp_path, monkeypatch):
    from pathlib import Path
    from spark.fleet import remediation as r

    # chmod failure inside the atomic replace (torn tail forces the replace path)
    log = tmp_path / "a.jsonl"
    audit = r.AuditLog(log)
    audit.append({"decision": "observed", "flag_key": "f"})
    log.write_text(log.read_text() + '{"torn')
    monkeypatch.setattr(r.os, "chmod", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    with pytest.raises(r.AuditLogError):
        audit.append({"decision": "observed", "flag_key": "g"})
    assert not list(tmp_path.glob(".audit-*"))  # temp file cleaned up by the handler
    monkeypatch.undo()

    # the cleanup unlink itself failing replaces the original error with an OSError that append() still types
    monkeypatch.setattr(r.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    monkeypatch.setattr(Path, "unlink", lambda *a, **k: (_ for _ in ()).throw(OSError("busy")))
    with pytest.raises(r.AuditLogError):
        audit.append({"decision": "observed", "flag_key": "h"})
    monkeypatch.undo()

    # lock release failing on LOCK_UN while the body succeeded
    import fcntl
    real = fcntl.flock

    def flaky(fh, op):
        if op == fcntl.LOCK_UN:
            raise OSError("unlock failed")
        return real(fh, op)

    monkeypatch.setattr(fcntl, "flock", flaky)
    with pytest.raises(r.AuditLogError):
        r.AuditLog(tmp_path / "b.jsonl").append({"decision": "observed", "flag_key": "f"})


def test_lock_acquire_failure_and_verify_oserror_are_typed(tmp_path, monkeypatch):
    import fcntl
    from pathlib import Path
    from spark.fleet import remediation as r

    log = r.AuditLog(tmp_path / "a.jsonl")
    log.append({"decision": "observed", "flag_key": "f"})
    real = fcntl.flock

    def no_lock(fh, op):
        if op == fcntl.LOCK_EX:
            raise OSError("cannot lock")
        return real(fh, op)

    monkeypatch.setattr(fcntl, "flock", no_lock)
    with pytest.raises(r.AuditLogError):
        log.append({"decision": "observed", "flag_key": "g"})
    monkeypatch.undo()

    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("io")))
    with pytest.raises(r.AuditLogError):
        log.verify()


def test_unresolved_attempt_counts_toward_executions(tmp_path):
    from spark.fleet.remediation import AuditLog
    audit = AuditLog(tmp_path / "audit.jsonl")
    audit.append({"decision": "attempting", "flag_key": "f"})
    audit.append({"decision": "attempting", "flag_key": "g"})
    audit.append({"decision": "failed", "flag_key": "g"})
    keys = [x["flag_key"] for x in audit.executions(0.0)]
    assert keys == ["f"]  # g has an outcome (failed, no change); f may be live and reserves budget
