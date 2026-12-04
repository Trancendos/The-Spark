# Activity log (append-only)

| ID | Date | Action | Result |
|---|---|---|---|
| ACT-0001 | 2026-12-04 | Located Drive "The Spark" folder; listed Drive roots | Done |
| ACT-0002 | 2026-12-04 | Investigated proposal's Phase 1 claims against Tranc3 HEAD 5cb80a5 | Most already fixed upstream; 2 changes would regress documented fixes (not applied); SSRF gap real |
| ACT-0003 | 2026-12-04 | Added `spark/fleet/` (v0.6.0), `/api/fleet`, 107 tests | Committed bfac3e1 |
| ACT-0004 | 2026-12-04 | Split `routes.py` into core + avatar + hub routers; original archived to `archive/api/routes-v0.5.0.py` | 36/36 operations identical (tested) |
| ACT-0005 | 2026-12-04 | Added `config/split-map.json` + validator; checked every Tranc3 path exists in the clone | 0 errors |
| ACT-0006 | 2026-12-04 | Added `config/boundaries.json` + AST boundary checker + tests | 0 violations; 123 tests pass |
| ACT-0007 | 2026-12-04 | Built Tranc3 SSRF patch; `git apply --check` against clone | Passes; NOT applied (read-only access) |
| ACT-0008 | 2026-12-04 | Audited real EA workbook | 0 errors, 15 `Unmapped` owner warnings |
| ACT-0009 | 2026-12-04 | Bounded Drive documentation scan; wrote splice map | Partial by design; see DOC-SPLICE-MAP |

## 2026-12-04 — Duty matrix (draft)
- Added `docs/architecture/DUTY-MATRIX.md` and a `duties` note in `config/split-map.json`, recording the owner's statement: Spark = MCP platform; API marketplace works alongside it; Infinity owns login/auth (Lighthouse probably token genesis); registries and docs belong in other locations that Spark reads.
- Nothing moved or deleted. Targets for fleet/governance modules await owner choice. 157 tests pass.
