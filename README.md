# The Spark

Autonomous engineering intelligence for the Trancendos estate: finds, repairs and prevents defects, with a
Turing's Hub routing layer and (candidate for relocation) a Cornelius avatar pipeline. FastAPI + SQLAlchemy.

**Version 0.6.0.** v0.5.0 is the base per `REPO-SPLIT-DECISIONS.md` (decision 2). `the-spark-v0.5.0.zip` is kept as shipped.

## v0.6.0 additions

- **Fleet governance** (`spark/fleet`, `/api/fleet`) — zero-cost MCP registry, licence ledger, tier-aware authorisation,
  closed-loop flag remediation, SSRF guard, CMDB audit, CVE watch. See `docs/fleet/MCP-FLEET.md`.
- **Architecture governance** (`spark/governance`) — split map validator and import-boundary checker.
  See `docs/architecture/CORE-SERVICE-BOUNDARIES.md`, `docs/architecture/SPLIT-MAP.md`, `docs/architecture/DOC-SPLICE-MAP.md`.
- **Router split** — `spark/api/avatar.py` and `hub.py` separated from `routes.py`; original in `archive/`.

## Run

```
pip install -e '.[dev]'
python -m pytest -q                      # 123 tests
python -m spark.governance.boundaries    # import boundaries
python -m spark.governance.splitmap [--tranc3 <checkout>]
python -m spark.fleet.ledger --markdown  # zero-cost / licence ledger
SPARK_API_TOKEN=<generated-token> uvicorn spark.main:app --host 127.0.0.1
```

API auth is default-deny and fail-closed: without `SPARK_API_TOKEN` the API answers 503. See `docs/security/API-AUTH.md`.

No GitHub Actions, workflows or Cloudflare Workers are used; checks run locally or in Forgejo.

## Open items needing the owner

Applying `patches/tranc3/*.patch`, creating Infinity-Core and the Turing's Hub repository, assigning owners for `Unmapped`
CMDB services, and approving any auto-remediation allow-list. Nothing is deleted: superseded code goes to `archive/`.
