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

import hashlib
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
    kind: str  # healthy | observed | proposal | executed | suppressed | blocked | failed
    flag_key: str | None
    reason: str
    evidence: dict = field(default_factory=dict)


# ----------------------------------------------------------------- protocols
class FlagProvider(Protocol):
    def get_flag(self, key: str) -> FlagState: ...
    def set_flag(self, key: str, enabled: bool, reason: str) -> None: ...


# --------------------------------------------------------------- audit trail
class AuditLog:
    """Append-only JSONL with a SHA-256 hash chain (tamper-evident, not tamper-proof)."""

    def __init__(self, path: str | Path, clock: Callable[[], float] = time.time):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def records(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    @staticmethod
    def _digest(prev: str, body: dict) -> str:
        return hashlib.sha256((prev + json.dumps(body, sort_keys=True, separators=(",", ":"))).encode()).hexdigest()

    def append(self, body: dict) -> dict:
        prior = self.records()
        prev = prior[-1]["hash"] if prior else "0" * 64
        entry = {"seq": len(prior), "ts": self.clock(), **body}
        entry["prev"] = prev
        entry["hash"] = self._digest(prev, {k: v for k, v in entry.items() if k not in ("hash",)})
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return entry

    def verify(self) -> tuple[bool, int | None]:
        prev = "0" * 64
        for i, rec in enumerate(self.records()):
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec.get("prev") != prev or rec.get("hash") != self._digest(prev, body) or rec.get("seq") != i:
                return False, i
            prev = rec["hash"]
        return True, None

    def executions(self, since: float, flag_key: str | None = None) -> list[dict]:
        return [
            r for r in self.records()
            if r.get("decision") == "executed" and r["ts"] >= since and (flag_key is None or r.get("flag_key") == flag_key)
        ]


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

        suspects = sorted(
            (
                c for c in changes
                if c.environment == signal.environment
                and 0 <= now - c.changed_at <= self.policy.correlation_window_s
                and (not c.affects or signal.service in c.affects)
            ),
            key=lambda c: c.changed_at,
            reverse=True,
        )
        if not suspects:
            return [self._log(Decision("observed", None, "degraded but no recent flag change correlates", asdict(signal)), signal, autonomy)]

        decisions: list[Decision] = []
        acted = False  # newest suspect only; re-evaluate on the next tick
        for change in suspects:
            decisions.append(self._decide(change, signal, autonomy, approvals, now, may_act=not acted))
            # A failed attempt also stops the cascade: do not move on to older flags.
            acted = acted or decisions[-1].kind in ("executed", "failed")
        return decisions

    # ------------------------------------------------------------ internals
    def _decide(self, change, signal, autonomy, approvals, now, *, may_act) -> Decision:
        ev = {"signal": asdict(signal), "change": asdict(change)}
        state = self.flags.get_flag(change.flag_key)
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
        try:
            self.flags.set_flag(change.flag_key, False, reason)
            after = self.flags.get_flag(change.flag_key)
        except Exception as exc:  # noqa: BLE001 - any provider failure must be recorded, not raised
            return self._log(Decision("failed", change.flag_key, f"provider error: {type(exc).__name__}", ev), signal, autonomy)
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
class FileFlagProvider:
    """flagd-format JSON file: {"flags": {key: {"state","variants","defaultVariant"}}}.

    A flag is "enabled" when defaultVariant is "on". Writes are atomic
    (temp file + rename) so a flagd file watcher never reads a half-written file.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def get_flag(self, key: str) -> FlagState:
        flag = self._load()["flags"].get(key)
        if flag is None:
            raise KeyError(key)
        return FlagState(key, flag.get("state") == "ENABLED" and flag.get("defaultVariant") == "on")

    def set_flag(self, key: str, enabled: bool, reason: str) -> None:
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
