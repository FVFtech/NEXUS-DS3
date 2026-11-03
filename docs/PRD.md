# Product Requirements Specification

## Summary
NEXUS phase 1 and phase 2 deliver an AWS-deployable, non-custodial institutional orchestration platform that keeps authoritative local state ACID-consistent, executes durable workflows with crash recovery, and makes custody and legal exposure explicit at every relevant boundary.

## Scope
- Phase 1: core orchestration engine, local ACID state store, durable workflows, idempotent retries, crash recovery, and auditable control plane.
- Phase 1: explicit custody, legal-exposure, and approval flags on accounts, workflows, and actions.
- Phase 1: AWS deployment support, encrypted secrets, and operational observability for a single environment.
- Phase 2: richer policy enforcement, scale, reconciliation/backfill, conditional approvals, and connector expansion.
- Phase 2: stronger operational controls, reporting, and extension points while preserving the same non-custodial guarantees.

## Workflows
- Create an account or wallet, classify custody/legal exposure, and gate restricted actions.
- Create a workflow, validate policy, persist it transactionally, and enqueue execution only after commit.
- Execute a step, write the result atomically, and advance state only after durable write confirmation.
- Recover after crash/restart by reading committed state and resuming only incomplete steps.
- Pause/resume/cancel workflows with a single authoritative state transition and audit entry.
- Trigger a custody/legal-exposure gate when risk classification changes.
- Inspect history, current state, retry count, failure reason, custody flag, and legal-exposure flag.

## Non-goals
- Taking custody of user assets, private keys, or funds.
- Providing legal advice or automatic compliance determinations.
- Relying on ephemeral in-memory state as the source of truth.
- Best-effort execution without durable retry/recovery/audit guarantees.
- Full product expansion beyond phase 1 and phase 2.

## Acceptance criteria
- Every workflow transition is atomically committed with its metadata.
- Restart resumes committed in-flight workflows without duplicating completed steps.
- Custody and legal-exposure flags are explicit and visible in API/UI reads.
- Custodial or legally sensitive workflows cannot execute without recorded approval.
- Repeated submission with the same idempotency key does not create duplicate executions.
- Every action has a persisted audit record with actor, timestamp, decision, before/after state, and failure reason.
- AWS deployment uses documented infrastructure primitives, encrypted secrets, and observability.
- Operators can pause, resume, and cancel workflows and see those changes reflected consistently.
- Dependency failure does not silently drop a workflow; the workflow is durably recorded as retryable or failed.
