"""FN-FLEET-REMEDIATE-001 - closed-loop flag rollback with governance gates.

Scenario: a flag change is followed by an error spike. The engine correlates the
spike with recent flag changes and, depending on the autonomy level, observes,
proposes, or disables the newest suspect flag - then re-reads the flag to prove
the action took effect. Every decision is written to a hash-chained audit log.

Autonomy levels reuse config/governance.yaml names:
  observe              report only
  propose              emit a proposal, change nothing
  constrained_execute  auto-disable ONLY flags on the policy allow-list
  approved_execute     disable when a valid, unexpired human approval exists

Disabling a flag is a reversible runtime change, not a repository change, which
is why it can be automated at all. Anything irreversible stays a proposal.

Standard library only; providers are injected so the engine is testable offline.
"""
from __future__ import annotations

import contextlib
import hashlib
import threading
import weakref
import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import urlencode

AUTONOMY = ("observe", "propose", "constrained_execute", "approved_execute")


# ---------------------------------------------------------------- data types
@dataclass(frozen=True)
class Signal:
    service: str
    error_rate: float  # 0..1 over the window
    samples: int
    baseline_error_rate: float = 0.0
    p95_ms: float | None = None
    environment: str = "production"
    observed_at: float = 0.0


@dataclass(frozen=True)
class FlagChange:
    flag_key: str
    changed_at: float
    changed_by: str = "unknown"
    environment: str = "production"
    affects: tuple[str, ...] = ()  # services; empty = unknown, treated as possible


@dataclass(frozen=True)
class FlagState:
    key: str
    enabled: bool


@dataclass(frozen=True)
class Approval:
    approver: str
    flag_key: str
    expires_at: float


@dataclass(frozen=True)
class Policy:
    error_rate_threshold: float = 0.05  # absolute floor
    relative_multiplier: float = 3.0  # and at least this x baseline
    min_samples: int = 50  # ignore thin data
    correlation_window_s: float = 900.0  # change must precede the spike by <= this
    cooldown_s: float = 1800.0  # per flag, after an executed action
    max_executions_per_hour: int = 3  # blast-radius cap across all flags
    auto_disable_allowlist: tuple[str, ...] = ()  # flags safe to disable unattended


@dataclass(frozen=True)
class Decision:
    kind: str  # healthy | observed | proposal | executed | applied_unverified | suppressed | blocked | failed
    flag_key: str | None
    reason: str
    evidence: dict = field(default_factory=dict)


# ----------------------------------------------------------------- protocols
class FlagProvider(Protocol):
    def get_flag(self, key: str) -> FlagState: ...
    def set_flag(self, key: str, enabled: bool, reason: str) -> None: ...


# ------------------------------------------------------------------ locking
class _PathLock:
    """A lock that can be weakly referenced, so the registry below forgets paths nobody is using."""

    __slots__ = ("lock", "__weakref__")

    def __init__(self) -> None:
        self.lock = threading.Lock()


# Weak values: an entry disappears once no caller holds its lock, so per-request temporary audit paths
# cannot grow this map without bound.
_THREAD_LOCKS: "weakref.WeakValueDictionary[str, _PathLock]" = weakref.WeakValueDictionary()
_THREAD_LOCKS_GUARD = threading.Lock()


class AuditLogError(RuntimeError):
    """The audit log cannot be read, locked or written. Never carries log contents or the full path."""


@contextlib.contextmanager
def file_lock(path: Path):
    """Serialise read-modify-write on ``path`` across threads and (where fcntl exists) processes.

    On platforms without fcntl (Windows) this is thread-level only; run a single writer process there.
    """
    key = str(path.resolve())
    with _THREAD_LOCKS_GUARD:
        path_lock = _THREAD_LOCKS.get(key)
        if path_lock is None:
            path_lock = _THREAD_LOCKS[key] = _PathLock()
    with path_lock.lock:
        try:
            import fcntl
        except ImportError:  # pragma: no cover - non-POSIX
            yield
            return
        lock_path = path.with_name(path.name + ".lock")
        try:
            lock_fh = open(lock_path, "a", encoding="utf-8")  # noqa: SIM115 - closed in the finally below
        except OSError as exc:
            raise AuditLogError(f"cannot open lock file for {path.name}: {type(exc).__name__}") from None
        try:
            try:
                fcntl.flock(lock_fh, fcntl.LOCK_EX)
            except OSError as exc:
                raise AuditLogError(f"cannot lock {path.name}: {type(exc).__name__}") from None
            try:
                yield
            finally:
                fcntl.flock(lock_fh, fcntl.LOCK_UN)
        finally:
            lock_fh.close()


def _keep_mode(original: Path, replacement: str) -> None:
    """mkstemp creates files 0600; carry the replaced file's permissions over so an atomic replace does not change them."""
    if original.exists():
        os.chmod(replacement, original.stat().st_mode & 0o777)


# --------------------------------------------------------------- audit trail
class AuditLog:
    """Append-only JSONL with a SHA-256 hash chain (tamper-evident, not tamper-proof)."""

    def __init__(self, path: str | Path, clock: Callable[[], float] = time.time):
        self.path = Path(path)
        self.clock = clock
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise AuditLogError(f"cannot create audit log directory for {self.path.name}: {type(exc).__name__}") from None

    def records(self) -> list[dict]:
        try:
            if not self.path.exists():
                return []
            lines = [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except (OSError, UnicodeDecodeError) as exc:
            raise AuditLogError(f"cannot read audit log {self.path.name}: {type(exc).__name__}") from None
        out: list[dict] = []
        for index, line in enumerate(lines):
            try:
                out.append(json.loads(line))
            except ValueError:
                if index == len(lines) - 1:
                    break  # torn final write (crash mid-append): ignore it; the next append overwrites the tail
                raise  # corruption anywhere else is tampering or damage and must surface
        return out

    @staticmethod
    def _digest(prev: str, body: dict) -> str:
        return hashlib.sha256((prev + json.dumps(body, sort_keys=True, separators=(",", ":"))).encode()).hexdigest()

    def append(self, body: dict) -> dict:
        """Append one chained record. Any file-system failure is raised as AuditLogError (never a bare OSError)."""
        try:
            return self._append(body)
        except OSError as exc:
            raise AuditLogError(f"cannot write audit log {self.path.name}: {type(exc).__name__}") from None

    def _append(self, body: dict) -> dict:
        with file_lock(self.path):  # read-last-hash + write must be one atomic step
            prior = self.records()
            prev = prior[-1]["hash"] if prior else "0" * 64
            entry = {"seq": len(prior), "ts": self.clock(), **body}
            entry["prev"] = prev
            entry["hash"] = self._digest(prev, {k: v for k, v in entry.items() if k not in ("hash",)})
            line = json.dumps(entry, sort_keys=True) + "\n"
            intact = "".join(json.dumps(r, sort_keys=True) + "\n" for r in prior)
            current = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
            if current != intact:  # records() skipped a partial final line: replace the file atomically
                fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".audit-", suffix=".tmp")
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        fh.write(intact + line)
                        fh.flush()
                        os.fsync(fh.fileno())
                    _keep_mode(self.path, tmp)
                    os.replace(tmp, self.path)
                except BaseException:
                    Path(tmp).unlink(missing_ok=True)
                    raise
            else:
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(line)
                    fh.flush()
                    os.fsync(fh.fileno())
        return entry

    def verify(self) -> tuple[bool, int | None]:
        prev = "0" * 64
        try:
            with file_lock(self.path):  # one consistent snapshot: an append between the two reads must not look like a torn tail
                recs = self.records()
                text = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
        except (OSError, UnicodeDecodeError) as exc:
            raise AuditLogError(f"cannot read audit log {self.path.name}: {type(exc).__name__}") from None
        if len([ln for ln in text.splitlines() if ln.strip()]) > len(recs):
            return False, len(recs)  # a torn final line is damage, not a valid chain
        for i, rec in enumerate(recs):
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec.get("prev") != prev or rec.get("hash") != self._digest(prev, body) or rec.get("seq") != i:
                return False, i
            prev = rec["hash"]
        return True, None

    def executions(self, since: float, flag_key: str | None = None) -> list[dict]:
        records = self.records()
        out: list[dict] = []
        for i, r in enumerate(records):
            if r["ts"] < since or (flag_key is not None and r.get("flag_key") != flag_key):
                continue
            decision = r.get("decision")
            if decision in ("executed", "applied_unverified"):
                out.append(r)
            elif decision == "attempting":
                # A write-ahead record with no later outcome for the same flag: the change may be live, so it
                # reserves budget (cooldown and hourly cap) until an outcome is recorded.
                resolved = any(n.get("flag_key") == r.get("flag_key") and n.get("decision") != "attempting" for n in records[i + 1:])
                if not resolved:
                    out.append(r)
        return out


# -------------------------------------------------------------------- engine
def is_degraded(signal: Signal, policy: Policy) -> bool:
    if signal.samples < policy.min_samples:
        return False
    floor = max(signal.baseline_error_rate * policy.relative_multiplier, policy.error_rate_threshold)
    return signal.error_rate >= floor


class RemediationEngine:
    def __init__(self, flags: FlagProvider, audit: AuditLog, policy: Policy = Policy(), clock: Callable[[], float] = time.time):
        self.flags, self.audit, self.policy, self.clock = flags, audit, policy, clock

    def evaluate(
        self,
        signal: Signal,
        changes: list[FlagChange],
        *,
        autonomy: str = "propose",
        approvals: tuple[Approval, ...] = (),
    ) -> list[Decision]:
        if autonomy not in AUTONOMY:
            raise ValueError(f"unknown autonomy level {autonomy!r}")
        now = self.clock()
        if not is_degraded(signal, self.policy):
            return [Decision("healthy", None, "signal within policy", {"error_rate": signal.error_rate, "samples": signal.samples})]

        # Causal ordering is judged against when the spike was observed (fall back to now for signals
        # that omit it), so a delayed or replayed signal cannot be blamed on a later change.
        observed = signal.observed_at or now
        suspects = sorted(
            (
                c for c in changes
                if c.environment == signal.environment
                and 0 <= observed - c.changed_at <= self.policy.correlation_window_s
                and (not c.affects or signal.service in c.affects)
            ),
            key=lambda c: c.changed_at,
            reverse=True,
        )
        if not suspects:
            return [self._log(Decision("observed", None, "degraded but no recent flag change correlates", asdict(signal)), signal, autonomy)]

        decisions: list[Decision] = []
        # Only the newest suspect may be acted on, whatever its outcome (blocked, suppressed, proposal,
        # failed or executed). Older suspects are proposals only; re-evaluate on the next tick.
        for index, change in enumerate(suspects):
            decisions.append(self._decide(change, signal, autonomy, approvals, now, may_act=index == 0))
        return decisions

    # ------------------------------------------------------------ internals
    def _decide(self, change, signal, autonomy, approvals, now, *, may_act) -> Decision:
        ev = {"signal": asdict(signal), "change": asdict(change)}
        try:
            state = self.flags.get_flag(change.flag_key)
        except Exception as exc:  # noqa: BLE001 - an unreadable flag must be recorded, not raised
            return self._log(Decision("failed", change.flag_key, f"cannot read flag: {type(exc).__name__}", ev), signal, autonomy)
        if not state.enabled:
            return self._log(Decision("suppressed", change.flag_key, "flag already disabled", ev), signal, autonomy)
        if autonomy == "observe":
            return self._log(Decision("observed", change.flag_key, "suspect flag; observe-only autonomy", ev), signal, autonomy)

        want_execute = autonomy in ("constrained_execute", "approved_execute")
        if want_execute:
            if not may_act:
                return self._log(Decision("proposal", change.flag_key, "older suspect; acting on newest first", ev), signal, autonomy)
            if self.audit.executions(now - self.policy.cooldown_s, change.flag_key):
                return self._log(Decision("suppressed", change.flag_key, "cooldown active", ev), signal, autonomy)
            if len(self.audit.executions(now - 3600)) >= self.policy.max_executions_per_hour:
                return self._log(Decision("blocked", change.flag_key, "hourly execution cap reached", ev), signal, autonomy)
            gate = self._gate(change, autonomy, approvals, now)
            if gate is not None:
                return self._log(Decision("proposal", change.flag_key, gate, ev), signal, autonomy)
            return self._execute(change, signal, autonomy, ev)
        return self._log(Decision("proposal", change.flag_key, "disable flag (awaiting decision)", ev), signal, autonomy)

    def _gate(self, change, autonomy, approvals, now) -> str | None:
        """Return None if execution is permitted, else the reason it is only a proposal."""
        if autonomy == "constrained_execute":
            if change.flag_key in self.policy.auto_disable_allowlist:
                return None
            return "flag not on auto-disable allow-list; needs approval"
        ok = any(a.flag_key == change.flag_key and a.approver.strip() and a.expires_at > now for a in approvals)
        return None if ok else "no valid approval for this flag"

    def _execute(self, change, signal, autonomy, ev) -> Decision:
        reason = f"auto-rollback: {signal.service} error_rate={signal.error_rate:.3f} after change by {change.changed_by}"
        # Write-ahead: record the intent before touching the flag. If the audit log cannot be written, do not act;
        # an unrecorded flag change would also escape the cooldown and hourly cap, which read this log.
        try:
            self.audit.append({"decision": "attempting", "flag_key": change.flag_key, "reason": reason,
                               "autonomy": autonomy, "service": signal.service, "evidence": ev})
        except (OSError, AuditLogError) as exc:
            return Decision("failed", change.flag_key, f"audit log unavailable, flag left unchanged: {type(exc).__name__}", ev)
        try:
            self.flags.set_flag(change.flag_key, False, reason)
        except Exception as exc:  # noqa: BLE001 - any provider failure must be recorded, not raised
            return self._log(Decision("failed", change.flag_key, f"provider error: {type(exc).__name__}", ev), signal, autonomy)
        try:
            after = self.flags.get_flag(change.flag_key)
        except Exception as exc:  # noqa: BLE001
            # The write was accepted but could not be read back: the change may be live, so it counts toward the
            # cooldown and hourly cap like an executed change instead of being recorded as a plain failure.
            return self._log(Decision("applied_unverified", change.flag_key, f"read-back failed: {type(exc).__name__}", ev), signal, autonomy)
        if after.enabled:
            return self._log(Decision("failed", change.flag_key, "post-condition failed: flag still enabled", ev), signal, autonomy)
        return self._log(Decision("executed", change.flag_key, "flag disabled and verified", ev), signal, autonomy)

    def _log(self, decision: Decision, signal: Signal, autonomy: str) -> Decision:
        self.audit.append({"decision": decision.kind, "flag_key": decision.flag_key, "reason": decision.reason,
                           "autonomy": autonomy, "service": signal.service, "evidence": decision.evidence})
        return decision


class MemoryFlagProvider:
    """In-memory provider for dry runs and tests. Unknown flags raise KeyError."""

    def __init__(self, flags: dict[str, bool]):
        self.flags = dict(flags)

    def get_flag(self, key: str) -> FlagState:
        return FlagState(key, self.flags[key])

    def set_flag(self, key: str, enabled: bool, reason: str) -> None:
        if key not in self.flags:
            raise KeyError(key)
        self.flags[key] = enabled


# ------------------------------------------------------- flag provider (file)
class FlagStoreError(RuntimeError):
    """The flag file cannot be read or is not a flagd-style document. Never carries file contents."""


class FileFlagProvider:
    """flagd-format JSON file: {"flags": {key: {"state","variants","defaultVariant"}}}.

    A flag is "enabled" when defaultVariant is "on". Writes are atomic
    (temp file + rename) so a flagd file watcher never reads a half-written file.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> dict:
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise FlagStoreError(f"flag file {self.path.name} is unreadable or not valid JSON: {type(exc).__name__}") from None
        if not isinstance(doc, dict) or not isinstance(doc.get("flags"), dict):
            raise FlagStoreError(f"flag file {self.path.name} has no 'flags' object")
        return doc

    def get_flag(self, key: str) -> FlagState:
        flag = self._load()["flags"].get(key)
        if flag is None:
            raise KeyError(key)
        return FlagState(key, flag.get("state") == "ENABLED" and flag.get("defaultVariant") == "on")

    def set_flag(self, key: str, enabled: bool, reason: str) -> None:
        try:
            with file_lock(self.path):  # one read-modify-write at a time so concurrent changes are not lost
                self._write_flag(key, enabled)
        except OSError as exc:
            raise FlagStoreError(f"cannot write flag file {self.path.name}: {type(exc).__name__}") from None

    def _write_flag(self, key: str, enabled: bool) -> None:
        doc = self._load()
        flag = doc["flags"].get(key)
        if flag is None:
            raise KeyError(key)
        flag.setdefault("variants", {"on": True, "off": False})
        flag["defaultVariant"] = "on" if enabled else "off"
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".flags-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(doc, fh, indent=2, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            _keep_mode(self.path, tmp)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


# --------------------------------------------------- signal provider (Prometheus)
class PrometheusSignalProvider:
    """Builds a Signal from the Prometheus HTTP API (GET /api/v1/query).

    The default PromQL assumes http_requests_total{service,status}. That metric
    shape is an ASSUMPTION about the target estate - override the templates to
    match the real instrumentation before relying on it.
    """

    ERR = 'sum(rate(http_requests_total{{service="{svc}",status=~"5.."}}[{win}]))'
    ALL = 'sum(rate(http_requests_total{{service="{svc}"}}[{win}]))'
    COUNT = 'sum(increase(http_requests_total{{service="{svc}"}}[{win}]))'

    def __init__(self, base_url: str, http_get: Callable[[str], dict], window: str = "5m", baseline_window: str = "1h"):
        self.base, self.http_get, self.win, self.base_win = base_url.rstrip("/"), http_get, window, baseline_window

    def _scalar(self, promql: str) -> float:
        body = self.http_get(f"{self.base}/api/v1/query?{urlencode({'query': promql})}")
        if body.get("status") != "success":
            raise RuntimeError("prometheus query failed")
        result = body["data"]["result"]
        return float(result[0]["value"][1]) if result else 0.0

    def _ratio(self, svc: str, win: str) -> float:
        total = self._scalar(self.ALL.format(svc=svc, win=win))
        return 0.0 if total <= 0 else self._scalar(self.ERR.format(svc=svc, win=win)) / total

    def get_signal(self, service: str, environment: str = "production") -> Signal:
        return Signal(
            service=service,
            error_rate=self._ratio(service, self.win),
            baseline_error_rate=self._ratio(service, self.base_win),
            samples=int(self._scalar(self.COUNT.format(svc=service, win=self.win))),
            environment=environment,
            observed_at=time.time(),
        )
