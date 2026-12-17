"""Default-deny bearer-token auth for the Spark HTTP API (local-first).

Model (see docs/security/API-AUTH.md for the full design):

* Tier 0 (Drew, the human operator) holds the operator token
  (``SPARK_API_TOKEN``) with every scope. Lesser tokens may be issued
  for read-only (``SPARK_API_READ_TOKEN``) or read+write
  (``SPARK_API_WRITE_TOKEN``) consumers. Registration of a consumer
  grants nothing by itself; a token *is* the grant, so issue one only
  per Drew-approved consumer and scope set.
* Default deny: every ``/api/*`` route requires a scope. Unknown
  ``/api/*`` paths require ``admin`` (operator only), so a future
  route is never accidentally public. Only ``GET /`` (dashboard
  shell, no data) and ``GET /api/health`` (liveness) are public.
* Fail closed: if no token is configured the API answers 503, it
  does not fall back to open. The single escape hatch is the
  explicit, loudly-logged ``SPARK_API_AUTH_DISABLED=1`` for local
  development and the test suite. Never set it when the process is
  reachable from anything but your own loopback session -- and
  remember Docker published ports and tunnels make remote callers
  look local (docs/security/EDGE-HARDENING-RUNBOOK.md).
* Tokens are compared as SHA-256 digests with ``hmac.compare_digest``
  and are never logged. Generate with ``secrets.token_urlsafe(32)``
  or stronger; configured tokens shorter than 32 characters are
  treated as misconfiguration (503), not accepted.
* Failed attempts are rate-limited per client address. There is no
  login endpoint and no session cookie: nothing to enumerate, fixate
  or CSRF. Bearer tokens are not ambient credentials, so cross-site
  form posts cannot ride them.

Zero-cost, stdlib only, no network calls, no new dependency.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import time
from urllib.parse import parse_qs

logger = logging.getLogger("spark.auth")

READ = "spark-api:read"
WRITE = "spark-api:write"
EXECUTE = "spark-api:execute"
ADMIN = "spark-api:admin"
ALL_SCOPES = frozenset({READ, WRITE, EXECUTE, ADMIN})

# Env var -> scopes granted to whoever presents that token.
_TOKEN_ENV = (
    ("SPARK_API_TOKEN", ALL_SCOPES),                    # Tier 0 operator
    ("SPARK_API_WRITE_TOKEN", frozenset({READ, WRITE})),
    ("SPARK_API_READ_TOKEN", frozenset({READ})),
)
_MIN_TOKEN_LEN = 32
_MAX_FAILURES = 30        # failed attempts per client per window
_FAILURE_WINDOW = 60.0    # seconds

# Public: no data, no state. Everything else under /api needs a scope.
_PUBLIC = frozenset({("GET", "/"), ("GET", "/api/health")})
# FastAPI's own docs surface is not part of the 44 application routes
# but still discloses the full schema; gate it like a read.
_DOCS_PATHS = frozenset({"/docs", "/redoc", "/openapi.json"})

# Routes whose POST reaches outside this process or runs code/work:
# caller-controlled validation execution, git clone/worktree, forge
# sync using server-side forge tokens, job claiming (hands payloads
# to a worker), and local-model chat (compute + prompt surface).
_EXECUTE_ROUTES = frozenset({
    ("POST", "/api/validate"),
    ("POST", "/api/workspaces"),
    ("POST", "/api/estate/sync"),
    ("POST", "/api/estate/sync-github"),
    ("POST", "/api/jobs/claim"),
    ("POST", "/api/imfy/chat"),
})

# Parameterised paths, normalised before classification so the table
# above stays exact-match and auditable.
_ID_SEGMENTS = (
    (re.compile(r"^/api/sboms/[^/]+$"), "/api/sboms/{repository_id}"),
    (re.compile(r"^/api/ecosystems/policy/[^/]+$"),
     "/api/ecosystems/policy/{ecosystem}"),
    (re.compile(r"^/api/avatar/sessions/[^/]+/turn$"),
     "/api/avatar/sessions/{session_id}/turn"),
    (re.compile(r"^/api/turings-hub/providers/[^/]+$"),
     "/api/turings-hub/providers/{provider_name}"),
    (re.compile(r"^/api/fleet/servers/[^/]+/promotion$"),
     "/api/fleet/servers/{server_id}/promotion"),
)
_KNOWN_TEMPLATES = frozenset({
    "/api/estate", "/api/repositories", "/api/patterns", "/api/kanban",
    "/api/imfy/status", "/api/scanners", "/api/tools/catalog",
    "/api/sboms/{repository_id}", "/api/foresight", "/api/ai-bom",
    "/api/jobs", "/api/ecosystems/policy/{ecosystem}",
    "/api/avatar/cornelius", "/api/avatar/toolchain",
    "/api/turings-hub", "/api/turings-hub/identities",
    "/api/turings-hub/providers",
    "/api/turings-hub/providers/{provider_name}",
    "/api/fleet", "/api/fleet/ledger",
    "/api/fleet/servers/{server_id}/promotion",
    "/api/immunity", "/api/ingest/sarif", "/api/ingest/cyclonedx",
    "/api/logic/assess", "/api/avatar/cornelius/plan",
    "/api/avatar/sessions", "/api/avatar/sessions/{session_id}/turn",
    "/api/turings-hub/route", "/api/turings-hub/identities/blueprint",
    "/api/turings-hub/translate", "/api/fleet/remediation/evaluate",
    "/api/fleet/guard/scan", "/api/fleet/guard/tool-definitions",
} | {path for _, path in _EXECUTE_ROUTES} | {"/api/health"})


def _normalise(path: str) -> str:
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    for pattern, template in _ID_SEGMENTS:
        if pattern.match(path):
            return template
    return path


def required_scope(method: str, path: str, query_string: str = "") -> str | None:
    """Scope needed for a request, or None if the route is public.

    Principles: reads are GET/HEAD; every POST needs at least write
    (stateless compute POSTs included -- a read consumer gets no
    guard oracle, hub routing or planning surface); the execute set
    above needs execute; anything unrecognised under /api needs
    admin, so new routes fail closed until classified here.
    """
    method = method.upper()
    template = _normalise(path)
    if (method, template) in _PUBLIC or (method, path) in _PUBLIC:
        return None
    if template in _DOCS_PATHS:
        return READ
    if not template.startswith("/api/") and template != "/api":
        return None  # non-API path: the app itself 404s; no data here
    if (method, template) in _EXECUTE_ROUTES:
        return EXECUTE
    if template not in _KNOWN_TEMPLATES or method not in ("GET", "HEAD", "POST"):
        return ADMIN
    if method in ("GET", "HEAD"):
        # GET /api/ai-bom?persist=true writes a snapshot: not a read.
        if template == "/api/ai-bom" and parse_qs(query_string).get(
                "persist", [""])[0].lower() in ("true", "1", "yes"):
            return WRITE
        return READ
    return WRITE


def _configured_tokens() -> tuple[dict[str, frozenset], bool]:
    """({sha256_hex: scopes}, misconfigured?) from the environment.

    Read per request so tests and rotation-by-restart behave the
    same way; the cost is three env lookups and a hash.
    """
    tokens: dict[str, frozenset] = {}
    misconfigured = False
    for env_name, scopes in _TOKEN_ENV:
        value = os.environ.get(env_name, "")
        if not value:
            continue
        if len(value) < _MIN_TOKEN_LEN:
            misconfigured = True
            logger.error("%s is set but shorter than %d characters; "
                         "refusing to accept it", env_name, _MIN_TOKEN_LEN)
            continue
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
        tokens[digest] = tokens.get(digest, frozenset()) | scopes
    return tokens, misconfigured


def authenticate(authorization: str | None) -> frozenset | None:
    """Scopes for a Bearer header, or None if absent/invalid."""
    if not authorization:
        return None
    scheme, _, presented = authorization.partition(" ")
    if scheme.lower() != "bearer" or not presented.strip():
        return None
    digest = hashlib.sha256(presented.strip().encode("utf-8")).hexdigest()
    tokens, _ = _configured_tokens()
    for known_digest, scopes in tokens.items():
        if hmac.compare_digest(digest, known_digest):
            return scopes
    return None


class _FailureLimiter:
    """Per-client failed-auth budget; blunt, in-memory, local only."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._failures: dict[str, list[float]] = {}

    def blocked(self, client: str) -> bool:
        now = self._clock()
        recent = [t for t in self._failures.get(client, [])
                  if now - t < _FAILURE_WINDOW]
        self._failures[client] = recent
        return len(recent) >= _MAX_FAILURES

    def record(self, client: str) -> None:
        self._failures.setdefault(client, []).append(self._clock())


class ApiAuthMiddleware:
    """Pure-ASGI middleware; no Starlette/FastAPI coupling."""

    def __init__(self, app):
        self.app = app
        self._limiter = _FailureLimiter()
        self._warned_disabled = False

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            # No websocket routes exist; default deny if one appears.
            if scope.get("path", "").startswith("/api"):
                await send({"type": "websocket.close", "code": 4401})
                return
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        path = scope.get("path", "/")
        query = scope.get("query_string", b"").decode("latin-1")
        needed = required_scope(method, path, query)
        if needed is None:
            await self.app(scope, receive, send)
            return

        if os.environ.get("SPARK_API_AUTH_DISABLED") == "1":
            if not self._warned_disabled:
                logger.warning(
                    "SPARK_API_AUTH_DISABLED=1: API auth is OFF. "
                    "Local development only; never expose this process.")
                self._warned_disabled = True
            await self.app(scope, receive, send)
            return

        client = (scope.get("client") or ("unknown",))[0]
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in scope.get("headers", [])}
        tokens, misconfigured = _configured_tokens()
        if not tokens:
            detail = ("API auth is misconfigured (token too short); "
                      "see docs/security/API-AUTH.md" if misconfigured
                      else "API auth is not configured; set SPARK_API_TOKEN "
                           "(see docs/security/API-AUTH.md)")
            logger.error("denying %s %s: %s", method, path, detail)
            await self._deny(send, 503, "auth_not_configured", detail)
            return
        if self._limiter.blocked(client):
            logger.warning("rate-limiting auth failures from %s", client)
            await self._deny(send, 429, "too_many_auth_failures",
                             "too many failed authentication attempts")
            return
        granted = authenticate(headers.get("authorization"))
        if granted is None:
            self._limiter.record(client)
            logger.warning("unauthenticated %s %s from %s (needs %s)",
                           method, path, client, needed)
            await self._deny(send, 401, "unauthenticated",
                             "a valid Bearer token is required",
                             {"www-authenticate": "Bearer"})
            return
        if needed not in granted:
            logger.warning("forbidden %s %s from %s (needs %s, has %s)",
                           method, path, client, needed, sorted(granted))
            await self._deny(send, 403, "insufficient_scope",
                             f"this route requires scope {needed}")
            return
        logger.info("authorised %s %s for %s", method, path, client)
        await self.app(scope, receive, send)

    @staticmethod
    async def _deny(send, status: int, code: str, detail: str,
                    extra_headers: dict | None = None) -> None:
        body = json.dumps({"detail": detail, "code": code}).encode()
        headers = [(b"content-type", b"application/json"),
                   (b"content-length", str(len(body)).encode())]
        for name, value in (extra_headers or {}).items():
            headers.append((name.encode(), value.encode()))
        await send({"type": "http.response.start", "status": status,
                    "headers": headers})
        await send({"type": "http.response.body", "body": body})
