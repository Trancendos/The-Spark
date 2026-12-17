# API authentication — default-deny bearer tokens

**Status:** implemented in `spark/core/auth.py`, wired in `spark/main.py`.
**Scope:** all 44 application routes (43 under `/api`, plus `GET /`),
plus FastAPI's `/docs`, `/redoc`, `/openapi.json`.
**Cost:** zero — stdlib only, no new dependency, no external IdP.

## Why

Before this change no route required authentication. Anyone who could
reach the port could, among other things: run validation commands in
the workspace (`POST /api/validate` with `execute: true`), clone
repositories and create repair worktrees (`POST /api/workspaces`),
trigger forge syncs using the server-side GitHub/GitLab/Bitbucket
tokens (`POST /api/estate/sync`), enqueue and claim jobs
(`POST /api/jobs`, `/api/jobs/claim` — claiming hands job payloads to
whoever asks), ingest findings/SBOMs, and read the whole estate
picture. "It only listens on loopback" is not a boundary on its own:
Docker published ports, tunnels, reverse proxies and other local
processes all reach loopback services, and a browser tab can POST to
localhost. Auth is therefore on by default, not an exposure-time
afterthought.

## Model

Tier 0 is Drew, the human operator. There are no user accounts, no
login endpoint and no sessions — deliberately, for a local-first
single-operator service. A token *is* a grant: issue one only for a
named consumer Drew has approved, with the narrowest scopes.

| Env var | Scopes | Intended holder |
|---|---|---|
| `SPARK_API_TOKEN` | read, write, execute, admin | Tier 0 operator (Drew) only |
| `SPARK_API_WRITE_TOKEN` | read, write | an approved automation that writes state |
| `SPARK_API_READ_TOKEN` | read | an approved read-only consumer |

Scopes: `spark-api:read` (GET/HEAD), `spark-api:write` (state-changing
and stateless-compute POSTs — a read consumer gets no guard oracle,
hub routing or planning surface), `spark-api:execute` (validation
execution, workspace clone/worktree, forge sync, job claim, local-model
chat), `spark-api:admin` (reserved; also the requirement for any
unrecognised `/api` path or method, so a future route fails closed
until it is classified in `spark/core/auth.py`).

Public, by design: `GET /` (dashboard shell — it holds no data; its
API calls authenticate) and `GET /api/health` (liveness only: service
name, version, status). Everything else, including the OpenAPI schema
and docs UIs, requires a token.

## Fail-closed behaviour

- No token configured → `503 auth_not_configured` for every protected
  route. The service never silently falls back to open.
- A configured token shorter than 32 characters → treated as
  misconfiguration, `503`, logged. Generate tokens with
  `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`.
- Missing/invalid token → `401` with `WWW-Authenticate: Bearer`;
  valid token, insufficient scope → `403 insufficient_scope`.
- Tokens are compared as SHA-256 digests via `hmac.compare_digest`
  and are never logged. Auth decisions (method, path, client, scope)
  are logged under `spark.auth`.
- Failed attempts are rate-limited per client address
  (30/minute → `429`). Behind a proxy every caller shares one
  address; that is one more reason not to expose this directly.
- Query-string tokens are not accepted (they leak into logs/history);
  `Authorization: Bearer <token>` is the only credential channel.
  Bearer tokens are not ambient, so there is no CSRF surface and no
  cookie to fixate.
- WebSocket connections under `/api` are refused (none exist today;
  default deny if one is added without classification).

### The one escape hatch

`SPARK_API_AUTH_DISABLED=1` turns auth off, with a loud startup
warning. It exists for local development and the test suite
(`tests/conftest.py` sets it; `tests/test_api_auth.py` overrides it
with real tokens). Never set it when the process is reachable from
anything beyond your own loopback session — and remember published
Docker ports and tunnels make remote callers look local
(`EDGE-HARDENING-RUNBOOK.md`). Prefer binding uvicorn to
`127.0.0.1` *and* keeping auth on; the two are complements.

## Route classification (44 routes)

Public (2): `GET /`, `GET /api/health`.

Read (21): `GET /api/estate`, `/api/repositories`,
`/api/ecosystems/policy/{ecosystem}`, `/api/patterns`, `/api/kanban`,
`/api/imfy/status`, `/api/scanners`, `/api/tools/catalog`,
`/api/sboms/{repository_id}`, `/api/foresight`, `/api/ai-bom`
(without `persist`), `/api/jobs`, `/api/avatar/cornelius`,
`/api/avatar/toolchain`, `/api/turings-hub`,
`/api/turings-hub/identities`, `/api/turings-hub/providers`,
`/api/turings-hub/providers/{provider_name}`, `/api/fleet`,
`/api/fleet/ledger`, `/api/fleet/servers/{server_id}/promotion`.

Write (15): `POST /api/immunity`, `/api/ingest/sarif`,
`/api/ingest/cyclonedx`, `/api/logic/assess`, `/api/foresight`,
`/api/jobs`, `/api/avatar/cornelius/plan`, `/api/avatar/sessions`,
`/api/avatar/sessions/{session_id}/turn`, `/api/turings-hub/route`,
`/api/turings-hub/identities/blueprint`, `/api/turings-hub/translate`,
`/api/fleet/remediation/evaluate`, `/api/fleet/guard/scan`,
`/api/fleet/guard/tool-definitions`; plus
`GET /api/ai-bom?persist=true` (it writes a snapshot).

Execute (6): `POST /api/validate` (whole route, including plan-only
calls — the middleware does not parse bodies to downgrade it),
`/api/workspaces`, `/api/estate/sync`, `/api/estate/sync-github`,
`/api/jobs/claim`, `/api/imfy/chat`.

## Operating it

```sh
export SPARK_API_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
# store that value in your secret store / .env (git-ignored), then:
uvicorn spark.main:app --host 127.0.0.1
curl -H "Authorization: Bearer $SPARK_API_TOKEN" http://127.0.0.1:8000/api/estate
```

The dashboard prompts for the operator token on its first `401` and
keeps it in memory for that tab only (never `localStorage`/
`sessionStorage`, so it dies with the tab and is not readable by
later page loads).

**Rotation:** generate a new token, update the secret store / `.env`
and every consumer, restart the process. The old token stops working
at restart; there is no overlap window in this prototype, so rotate
read/write consumer tokens during a quiet moment. **Revocation** of a
consumer token is the same operation (replace or unset its env var
and restart). If the operator token leaks, rotate it first and treat
the host as untrusted until you have checked `spark.auth` logs —
execute scope is effectively local code execution by design.

## Known limits / future work (not in this change)

- One token per scope tier, not per consumer: two read consumers
  share `SPARK_API_READ_TOKEN`, so revoking one revokes both. The
  MCP router's consumer registry (per-consumer grants, expiry,
  hashed tokens, revocation) is the model to adopt here if the API
  ever serves more than a couple of named consumers.
- No token expiry; rotation is manual. No TLS — bearer tokens over
  plain HTTP are only safe on loopback or inside a tunnel/VPN you
  control. Do not port-forward this service.
- Rate limiting is in-memory and per-process.
- `POST /api/validate` plan-only calls need execute scope (see
  above). Splitting plan from execute is a small follow-up.
