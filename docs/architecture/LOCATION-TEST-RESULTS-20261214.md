# LOCATION-TEST-RESULTS-20261214 - first recorded test run across the Locations

Run 2026-12-14 on Tranc3 @ 996c8a2 (shallow), Python 3.13 sandbox, each test file on its own with a 45 second limit. Free packages added to the sandbox only: aiohttp, email-validator, pytest-asyncio, pyotp, redis, python-jose. Raw results: `LOCATION-TEST-RESULTS-20261214.json`.

**Read this carefully.** A "Location's tests" here are test files that *mention* the Location (the heuristic from `tools/location_evidence.py`), not tests proven to exercise it. A pass shows those files pass in this sandbox. It does not show the service runs in production, and `torch` and `bcrypt` were not installed, so files needing them are not counted as failures of the code.

Result: **88 of 98 files pass.** Locations with every referenced file passing: 31. With some failing: 6. With no test file mentioning them: 6.

| # | Location | Referenced test files | Not passing |
|---|---|---|---|
| 1 | Luminous | all 6 pass |  |
| 2 | The HIVE | all 3 pass |  |
| 3 | The Nexus | all 11 pass |  |
| 4 | The Town Hall | 5 of 9 pass | test_cir.py, test_townhall.py, test_townhall_itsm.py, test_townhall_routing.py |
| 5 | API Marketplace | all 1 pass |  |
| 6 | Arcadia | no test file mentions it |  |
| 7 | Arcadian Exchange | all 4 pass |  |
| 8 | Royal Bank of Arcadia | all 5 pass |  |
| 9 | The Artifactory | no test file mentions it |  |
| 10 | Warp Radio | all 5 pass |  |
| 11 | Fabulousa | no test file mentions it |  |
| 12 | Imaginarium | all 4 pass |  |
| 13 | Sashas Photo Studio | all 1 pass |  |
| 14 | TateKing | all 4 pass |  |
| 15 | The Studio | all 5 pass |  |
| 16 | TranceFlow | all 2 pass |  |
| 17 | ChronosSphere | 3 of 4 pass | test_ci_register.py |
| 18 | DevOcity | all 3 pass |  |
| 19 | Section 7 | all 2 pass |  |
| 20 | The Citadel | no test file mentions it |  |
| 21 | Think Tank | 4 of 6 pass | test_full_suite.py, test_thinktank_routes.py |
| 22 | Turing's Hub | 12 of 13 pass | test_tranc3_ml.py |
| 23 | The Chaos Party | all 1 pass |  |
| 24 | The Digital Grid | all 5 pass |  |
| 25 | The Lab | 5 of 6 pass | test_ci_register.py |
| 26 | The Workshop | no test file mentions it |  |
| 27 | DocUtari | all 3 pass |  |
| 28 | The Academy | all 2 pass |  |
| 29 | The Basement | all 2 pass |  |
| 30 | The Library | all 3 pass |  |
| 31 | The Observatory | all 7 pass |  |
| 32 | The Spark | 16 of 18 pass | test_compatibility.py, test_penetration.py |
| 33 | Cryptex | all 6 pass |  |
| 34 | Infinity | all 14 pass |  |
| 35 | The Ice Box | all 2 pass |  |
| 36 | The Lighthouse | all 4 pass |  |
| 37 | The Void | all 5 pass |  |
| 38 | The Warp Tunnel | no test file mentions it |  |
| 39 | I-Mind | all 2 pass |  |
| 40 | Resonate | all 1 pass |  |
| 41 | Tranquility | all 1 pass |  |
| 42 | VRAR3D | all 2 pass |  |
| 43 | tAimra | all 1 pass |  |

Files not passing: test_ci_register.py (rc 1), test_cir.py (rc 1, missing bcrypt), test_compatibility.py (rc 1), test_full_suite.py (rc 5), test_penetration.py (rc 1), test_thinktank_routes.py (rc 2, missing torch), test_townhall.py (rc 1, missing bcrypt), test_townhall_itsm.py (rc 1, missing bcrypt), test_townhall_routing.py (rc 1, missing bcrypt), test_tranc3_ml.py (rc 5).

Causes seen: `bcrypt` and `torch` not installed in the sandbox (environment); `rc 5` means pytest collected no tests. The `rc 1` files fail on assertions or runtime errors and need reading before anyone can say whether the code or the sandbox is at fault. That is the next task, not a conclusion.

## Why the three files that fail on assertions fail (read 2026-12-14)

| File | Cause | Code fault or sandbox |
|---|---|---|
| `test_ci_register.py` | Git submodules `compliance/magna-carta` and `workers/cranbania` are declared but not checked out in the shallow clone. The register code refuses to run on a partial tree. | Sandbox. Needs `git submodule update --init --recursive`. |
| `test_compatibility.py` | `NodeType.SPARK_TOOL` is in the enum but not in the node registry. | **Real fault** (Issue ISS-TWH-001 proposed). |
| `test_penetration.py` | A failed workflow leaves `ExecutionState.error` as `None` where the test (and the security log) expects a string. | **Real fault** (Issue ISS-SEC-001 proposed). |
