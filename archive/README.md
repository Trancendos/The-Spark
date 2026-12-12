# Archive (human review queue)

Nothing is deleted from this repository. Code that is superseded or moved is copied here first,
with the reason and the replacing location, so a human can review it before it is removed for good.

| Item | Archived from | Replaced by | Why |
|---|---|---|---|
| `api/routes-v0.5.0.py` | `spark/api/routes.py` @ v0.5.0 | `spark/api/routes.py` + `avatar.py` + `hub.py` | Domain routers split so avatar/hub can leave Spark independently (ACT-0004). Parity test: `tests/test_governance.py`. |
