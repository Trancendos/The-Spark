import json

import pytest

from spark.services.hub_config import HubConfigError, load_hub_config


def test_example_config_loads_real_identities():
    cfg = load_hub_config()
    assert {"cornelius", "imfy"} <= {i.id for i in cfg.identities}
    assert cfg.policy.require_zero_cost is True and cfg.policy.allow_cloud is False


def test_adding_an_identity_needs_no_code(tmp_path):
    path = tmp_path / "hub.yaml"
    path.write_text("identities:\n  - {id: a, display_name: A, role: r, preferred_capabilities: [text, mcp]}\n  - {id: b, display_name: B, role: r}\n")
    assert [i.id for i in load_hub_config(path).identities] == ["a", "b"]


def test_json_is_accepted_as_a_fallback_format(tmp_path):
    path = tmp_path / "hub.json"
    path.write_text(json.dumps({"identities": [{"id": "a", "display_name": "A", "role": "r"}]}))
    assert load_hub_config(path).identities[0].id == "a"


@pytest.mark.parametrize("body,needle", [
    ("identities:\n  - {id: a, display_name: A}\n", "role"),
    ("identities:\n  - {id: a, display_name: A, role: r, autonomy: god}\n", "autonomy"),
    ("identities:\n  - {id: a, display_name: A, role: r, preferred_capabilities: [telepathy]}\n", "capability"),
    ("identities:\n  - {id: a, display_name: A, role: r, colour: red}\n", "unknown field"),
    ("identities:\n  - {id: a, display_name: A, role: r}\n  - {id: a, display_name: B, role: r}\n", "duplicate"),
    ("hub: {bogus: 1}\n", "unknown field"),
    ("identities: nope\n", "list"),
])
def test_bad_config_names_the_problem(tmp_path, body, needle):
    path = tmp_path / "hub.yaml"
    path.write_text(body)
    with pytest.raises(HubConfigError, match=needle):
        load_hub_config(path)


def test_identities_endpoint():
    from fastapi.testclient import TestClient

    from spark.main import app

    body = TestClient(app).get("/api/turings-hub/identities").json()
    assert body["identities"] and body["policy"]["require_zero_cost"] is True


def test_non_utf8_and_directory_paths_raise_hub_config_error(tmp_path):
    binary = tmp_path / "bin.yaml"
    binary.write_bytes(b"\xff\xfe\x00bad")
    for target in (binary, tmp_path, tmp_path / "missing.yaml"):
        with pytest.raises(HubConfigError):
            load_hub_config(target)


# --- review follow-ups: strict validation of identity fields and policy types
import pytest as _pytest
from spark.services.hub_config import HubConfigError as _Err, load_hub_config as _load


def _write(tmp_path, text):
    p = tmp_path / "hub.yaml"
    p.write_text(text, encoding="utf-8")
    return p


@_pytest.mark.parametrize("body", [
    "identities:\n  - id: a\n    display_name: A\n    role:\n",
    "identities:\n  - id:\n    display_name: A\n    role: r\n",
    "identities:\n  - id: [a]\n    display_name: A\n    role: r\n",
    "identities:\n  - id: a\n    display_name: A\n    role: r\n    traits: {when: 2026-01-01}\n",
    "identities: {}\n",
    "hub: []\n",
    "hub:\n  allow_cloud: 'false'\n",
    "identities:\n  - id: a\n    display_name: A\n    role: r\n    1: x\n",
])
def test_invalid_hub_config_raises_typed_error(tmp_path, body):
    with _pytest.raises(_Err):
        _load(_write(tmp_path, body))


def test_blueprint_built_in_code_rejects_unknown_autonomy_and_policy():
    from spark.services.turings_hub import AIIdentityBlueprint

    with pytest.raises(ValueError, match="autonomy"):
        AIIdentityBlueprint(id="a", display_name="A", role="r", autonomy="root")
    with pytest.raises(ValueError, match="provider_policy"):
        AIIdentityBlueprint(id="a", display_name="A", role="r", provider_policy="anything")
    assert AIIdentityBlueprint(id="a", display_name="A", role="r", autonomy="observe").autonomy == "observe"
