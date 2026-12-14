import json
import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import entity_resolve as er  # noqa: E402
import observatory_collect as oc  # noqa: E402


def listener():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(8)
    return s, s.getsockname()[1]


def closed_port():
    s, p = listener()
    s.close()
    return p


def cfg(targets, **kw):
    base = {"authorised": {"hosts": [], "cidrs": ["127.0.0.0/8"]}, "targets": targets}
    base.update(kw)
    return base


def run(c, **kw):
    return oc.collect(c, kw.get("workers", 4), 0.5, kw.get("max_probes", 100), kw.get("baseline"))


def test_open_port_is_seen_and_closed_port_is_not():
    srv, up = listener()
    try:
        obs, cov = run(cfg([{"id": "up", "host": "127.0.0.1", "ports": [up]}, {"id": "down", "host": "127.0.0.1", "ports": [closed_port()]}]))
    finally:
        srv.close()
    assert [o["id"] for o in obs] == ["up"] and obs[0]["ports_open"] == [up]
    assert cov["targets_seen"] == ["up"] and cov["targets_not_seen"] == ["down"]
    assert cov["reconciled"] and cov["complete"] and cov["probes_planned"] == cov["probes_done"] == 2
    assert cov["limits"]


def test_unauthorised_target_is_refused_never_probed_and_reported():
    srv, p = listener()
    try:
        c = cfg([{"id": "x", "host": "127.0.0.1", "ports": [p]}])
        c["authorised"]["cidrs"] = ["10.0.0.0/8"]
        obs, cov = run(c)
    finally:
        srv.close()
    assert obs == [] and cov["targets_refused_unauthorised"] == ["x"] and cov["probes_planned"] == 0
    assert not cov["complete"] and cov["reconciled"]


def test_expected_target_that_is_missing_is_flagged_and_exit_is_1(tmp_path, capsys):
    t = tmp_path / "t.json"
    t.write_text(json.dumps(cfg([{"id": "gone", "host": "127.0.0.1", "ports": [closed_port()]}], expected=["gone", "never-declared"])))
    assert oc.main(["--targets", str(t), "--timeout", "0.5", "--coverage", str(tmp_path / "c.json")]) == 1
    cov = json.load(open(tmp_path / "c.json"))
    assert cov["expected_not_seen"] == ["gone", "never-declared"]


def test_sweep_finds_undeclared_host_as_unclassified_and_skips_declared_ones():
    srv, p = listener()
    try:
        obs, cov = run(cfg([], sweeps=[{"cidr": "127.0.0.1/32", "ports": [p]}]))
        assert [u["host"] for u in cov["undeclared_hosts_found"]] == ["127.0.0.1"]
        obs2, cov2 = run(cfg([{"id": "known", "host": "127.0.0.1", "ports": [p]}], sweeps=[{"cidr": "127.0.0.1/32", "ports": [p]}]))
    finally:
        srv.close()
    assert obs[0]["id"] == "net:127.0.0.1" and obs[0]["labels"] == {}
    assert cov2["undeclared_hosts_found"] == [] and cov2["targets_seen"] == ["known"]
    reg = {"entities": []}
    out = er.resolve(obs, er.load_json("config/entity-frameworks.json"), er.load_json("config/entity-discovery-rules.json"), reg, {})
    assert out[0]["status"] == "unclassified"  # never guessed


def test_sweep_outside_authorised_range_and_over_the_probe_cap_are_rejected():
    for bad in (cfg([], sweeps=[{"cidr": "10.0.0.0/30", "ports": [80]}]),):
        try:
            run(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("unauthorised sweep accepted")
    try:
        run(cfg([], sweeps=[{"cidr": "127.0.0.0/24", "ports": [80, 443]}]), max_probes=100)
    except ValueError:
        return
    raise AssertionError("probe cap not enforced")


def test_malformed_config_exits_2_and_writes_nothing(tmp_path):
    for bad in ({"authorised": {}, "targets": [{"id": "a", "host": "h", "ports": [0]}]}, [1], {"targets": []},
                {"authorised": {"hosts": [], "cidrs": []}, "targets": [{"id": "a", "host": "h", "ports": [80]}, {"id": "a", "host": "h", "ports": [80]}]}):
        t = tmp_path / "t.json"
        t.write_text(json.dumps(bad))
        out = tmp_path / "o.json"
        assert oc.main(["--targets", str(t), "--observations", str(out)]) == 2 and not out.exists()


def test_drift_against_a_baseline():
    srv, p = listener()
    try:
        _, cov = run(cfg([{"id": "up", "host": "127.0.0.1", "ports": [p]}]), baseline={"old"})
    finally:
        srv.close()
    assert cov["drift"] == {"appeared": ["up"], "disappeared": ["old"]}
