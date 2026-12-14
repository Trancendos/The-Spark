"""TOOL-LEDGER-001: an append-only ledger of scan runs, scored against hand-verified truth, plus simple reliability statistics.

Standard library only. It learns from the runs that came before: how complete each run was, which targets are reliably seen,
which flap, and whether the lessons register's guards still exist. The numbers are plain frequencies, not a forecast model.

    python tools/scan_ledger.py record --coverage COV.json [--observations OBS.json] [--truth TRUTH.json] [--ledger logs/scan-ledger.jsonl]
    python tools/scan_ledger.py report [--ledger L] [--window 10]
    python tools/scan_ledger.py check-lessons [--lessons config/scan-lessons.json]

TRUTH.json is written by a person, separately from any scan: {"exists": [ids known to exist], "absent": [ids known not to exist]}.
Exit 0 ok; 1 `report` found at-risk targets or `check-lessons` found a missing guard; 2 unreadable or malformed input.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_ledger(path):
    """Return (runs, malformed line count). A damaged line is counted, never silently dropped."""
    runs, bad = [], 0
    if not os.path.exists(path):
        return runs, bad
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                run = json.loads(line)
                if (not isinstance(run, dict) or not isinstance(run.get("run_id"), str)
                        or not all(isinstance(run.get(k), list) for k in ("seen", "not_seen", "expected_not_seen"))):
                    raise ValueError
                runs.append(run)
            except ValueError:
                bad += 1
    return runs, bad


def score(seen, truth):
    """Compare what a run saw with what a person verified. Unverified extras are counted, not judged."""
    exists, absent = set(truth.get("exists", [])), set(truth.get("absent", []))
    seen = set(seen)
    return {"truth_exists": len(exists), "recall": round(len(seen & exists) / len(exists), 3) if exists else None,
            "missed": sorted(exists - seen), "false_alive": sorted(seen & absent), "seen_unverified": sorted(seen - exists - absent)}


def make_run(cov, obs, truth):
    seen = sorted(o["id"] for o in obs) if obs is not None else sorted(cov.get("targets_seen", []))
    body = json.dumps({"cov": cov, "seen": seen}, sort_keys=True)
    run = {"run_id": hashlib.sha256(body.encode()).hexdigest()[:16], "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "scanned_at": cov.get("scanned_at"), "seen": seen, "not_seen": sorted(cov.get("targets_not_seen", [])),
           "refused": sorted(cov.get("targets_refused_unauthorised", [])), "unresolved": sorted(cov.get("targets_unresolved", [])),
           "expected_not_seen": sorted(cov.get("expected_not_seen", [])), "complete": bool(cov.get("complete")),
           "reconciled": bool(cov.get("reconciled")), "probes": [cov.get("probes_planned"), cov.get("probes_done")]}
    if truth is not None:
        run["score"] = score(seen, truth)
    return run


def append_run(path, run):
    runs, _ = read_ledger(path)
    if any(r["run_id"] == run["run_id"] for r in runs):
        return False
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(run, sort_keys=True) + "\n")
    return True


def report(runs, window):
    """Per-target seen rate and flapping over the last `window` runs; Laplace-smoothed chance of a miss next time."""
    recent = runs[-window:]
    n = len(recent)
    ids = sorted({i for r in recent for i in r["seen"] + r["not_seen"] + r["expected_not_seen"]})
    targets = {}
    for i in ids:
        states = [i in r["seen"] for r in recent if i in r["seen"] or i in r["not_seen"] or i in r["expected_not_seen"]]
        m = len(states)
        misses = states.count(False)
        flaps = sum(1 for a, b in zip(states, states[1:]) if a != b)
        p_miss = round((misses + 1) / (m + 2), 2)
        label = "insufficient data (need 3+ runs)" if m < 3 else ("at risk" if flaps >= 2 or p_miss >= 0.3 else "stable")
        targets[i] = {"runs_with_state": m, "seen_rate": round(states.count(True) / m, 2) if m else None, "flaps": flaps,
                      "chance_missed_next_run": p_miss, "status": label}
    recalls = [r["score"]["recall"] for r in recent if r.get("score") and r["score"]["recall"] is not None]
    return {"runs_considered": n, "complete_runs": sum(1 for r in recent if r["complete"]),
            "mean_recall_vs_truth": round(sum(recalls) / len(recalls), 3) if recalls else None, "runs_scored": len(recalls),
            "false_alive_ever": sorted({i for r in recent if r.get("score") for i in r["score"]["false_alive"]}),
            "targets": targets, "at_risk": sorted(k for k, v in targets.items() if v["status"] == "at risk"),
            "note": "Plain frequencies over the recorded window, not a forecast. A target with fewer than 3 observations is not rated."}


def check_lessons(lessons, base="."):
    problems = []
    for les in lessons:
        need = les.get("guard")
        if les.get("status") in ("guarded", "partial") and (not need or not os.path.exists(os.path.join(base, need))):
            problems.append("%s claims a guard but %r does not exist" % (les.get("id"), need))
        if les.get("status") == "open" and need:
            problems.append("%s is open but names a guard" % les.get("id"))
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--coverage", required=True)
    r.add_argument("--observations")
    r.add_argument("--truth")
    r.add_argument("--ledger", default="logs/scan-ledger.jsonl")
    p = sub.add_parser("report")
    p.add_argument("--ledger", default="logs/scan-ledger.jsonl")
    p.add_argument("--window", type=int, default=10)
    c = sub.add_parser("check-lessons")
    c.add_argument("--lessons", default="config/scan-lessons.json")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "record":
            cov = load_json(a.coverage)
            obs = load_json(a.observations) if a.observations else None
            truth = load_json(a.truth) if a.truth else None
            if not isinstance(cov, dict) or not isinstance(cov.get("targets_seen", []), list):
                raise ValueError("coverage must be the report written by observatory_collect.py")
            if obs is not None and not (isinstance(obs, list) and all(isinstance(o, dict) and isinstance(o.get("id"), str) for o in obs)):
                raise ValueError("observations must be a list of objects with a string id")
            if truth is not None and not (isinstance(truth, dict) and all(isinstance(truth.get(k, []), list) for k in ("exists", "absent"))):
                raise ValueError("truth must hold lists named exists and absent")
            run = make_run(cov, obs, truth)
            added = append_run(a.ledger, run)
            print(json.dumps({"run_id": run["run_id"], "added": added, "score": run.get("score")}, indent=1))
            return 0
        if a.cmd == "report":
            if a.window < 1:
                raise ValueError("--window must be at least 1")
            runs, bad = read_ledger(a.ledger)
            out = report(runs, a.window)
            out["damaged_ledger_lines"] = bad
            print(json.dumps(out, indent=1))
            return 1 if out["at_risk"] or bad else 0
        problems = check_lessons(load_json(a.lessons).get("lessons", []))
        print(json.dumps({"problems": problems}, indent=1))
        return 1 if problems else 0
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
