---
name: tranc3-cmdb-audit
description: Audit the Tranc3 EA workbook CSVs (service inventory vs deployments) for duplicates, orphans, dangling links and missing owners. Use when asked to check CMDB integrity or before registering services.
---
# Tranc3 CMDB audit (FN-FLEET-CMDB-001)

Read-only. Autonomy: observe.

1. Locate the workbook directory (`docs/architecture/ea-workbook/` in Tranc3).
2. Run `python -m spark.fleet.cmdb_audit <workbook_dir>`.
3. Report errors first (CMDB-001…007), then warnings (CMDB-008 `Unmapped` owners). Exit code 1 means errors exist.
4. Never edit the CSVs; propose the corrected rows instead and let a human apply them.
