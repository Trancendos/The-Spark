from spark.services.turings_hub import resolve_provider, generic_identity_template, hub_blueprint
from spark.services.model_router import RouteRequest, rank_routes, route
from spark.services.portable_envelope import PortableTurn, to_openai_chat, to_openai_responses, to_anthropic_messages


def test_aliases_and_client_types():
    assert resolve_provider("Claude").id == "anthropic"
    assert resolve_provider("ClaudeCode").id == "claude-code"
    assert resolve_provider("Grok").id == "xai"
    assert resolve_provider("qrok").id == "xai"
    assert resolve_provider("Kilo Code").kind.value == "coding_agent"


def test_default_router_stays_zero_cost_and_local():
    ranked = rank_routes(RouteRequest(required_capabilities=("text", "tools")))
    assert ranked
    assert ranked[0].provider_id in {"local-llamacpp", "ollama", "lmstudio", "tranc3"}
    assert all(c.provider_id not in {"openai", "anthropic", "xai"} for c in ranked)


def test_cloud_provider_can_be_explicitly_enabled():
    result = route(RouteRequest(required_capabilities=("text", "tools"), local_first=False, require_zero_cost=False, allow_cloud=True, preferred_provider="anthropic", privacy_sensitive=False))
    assert result["selected"]["provider_id"] == "anthropic"


def test_identity_is_provider_independent():
    ident = generic_identity_template("model-17", "Model Seventeen", "research specialist", domains=("research", "science"))
    assert ident.provider_policy == "local_first"
    assert ident.fingerprint
    assert "provider" not in ident.traits


def test_portable_envelope_translates_without_losing_identity_state():
    turn = PortableTurn(identity_id="cornelius", user_input="Analyse this repository", system_context="Be evidence driven")
    assert to_openai_chat(turn)["messages"][0]["role"] == "system"
    assert to_openai_responses(turn)["instructions"] == "Be evidence driven"
    assert to_anthropic_messages(turn)["system"] == "Be evidence driven"
    assert turn.canonical()["identity_id"] == "cornelius"


def test_hub_target_is_generic_40_plus():
    hub = hub_blueprint()
    assert hub["identity_count_design_target"] == "40+"
    assert "identity is independent from model provider" in hub["principles"]
