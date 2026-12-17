"""Test-suite auth posture.

The API is default-deny and fail-closed (spark/core/auth.py), so the
suite explicitly opts out via the documented local-dev escape hatch.
tests/test_api_auth.py overrides this per-test with real tokens and
asserts the deny paths; nothing here weakens the shipped default.
"""
import pytest


@pytest.fixture(autouse=True)
def _auth_disabled_for_suite(monkeypatch):
    monkeypatch.setenv("SPARK_API_AUTH_DISABLED", "1")
    for name in ("SPARK_API_TOKEN", "SPARK_API_WRITE_TOKEN",
                 "SPARK_API_READ_TOKEN"):
        monkeypatch.delenv(name, raising=False)
