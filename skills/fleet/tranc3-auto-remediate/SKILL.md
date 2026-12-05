---
name: tranc3-auto-remediate
description: Evaluate whether a service error spike correlates with a recent feature-flag change and propose (or, if approved, perform) disabling that flag. Use for incident triage involving flags.
---
# Closed-loop flag remediation (FN-FLEET-REMEDIATE-001)

Default autonomy: propose. Never exceed it without a human approval.

1. Gather a signal (error rate, samples, baseline) and the recent flag changes (flag, age, who).
2. Call `POST /api/fleet/remediation/evaluate` (dry run) and read the decision kind.
3. `proposal` → present it with the evidence and ask for approval. Execution is a separate, owner-approved path using
   `RemediationEngine` with a real `FlagProvider`; the allow-list defaults to empty.
4. Verify the audit chain (`AuditLog.verify()`) after any execution and report failures plainly.
