# Verification Criteria and Rubric

External qualification is recorded separately in the [dependency register](EXTERNAL_DEPENDENCIES.md). Run `python -m nexus.readiness --validate` for register/report consistency and the applicable [readiness gates](READINESS.md) for the exact target scope. Local acceptance tests do not satisfy external dependencies. See the [Phase 7 report](PHASE7_REPORT.md) for all 11 current statuses and missing evidence.

## Acceptance criteria
- Phase 1 canonical ledger reserves funds, posts entries, and finalizes an approved transfer.
- Policy and compliance checks route missing metadata to review or denial as designed.
- Bank-rail flow reaches a terminal state without manual intervention in the happy path.
- Token/chain-rail flow reaches a terminal state without manual intervention in the happy path.
- Completed transfers leave an auditable trail with persisted ledger entries and transfer state.
- Finalized transfers and balances survive process restart and remain recoverable.
- Phase 2 partner-pilot path can be exercised end to end in a pilot configuration using the same canonical ledger and policy controls.
- Review-bound transfers are visible as reviewable states and distinguishable from finalized transfers.
- Liquidity routing decisions are represented in execution trace or persisted metadata.
- Escrow or DvP extensions preserve reservation/finalization/auditability invariants.
- No phase 3+ capability is claimed unless separately implemented and evidenced.

## Verification rubric
- Unit: ledger arithmetic, policy decisions, orchestration state transitions, routing.
- Integration: end-to-end flow across service boundaries and adapter mocks.
- Database: persistence and restart recovery.
- Contract: request/response shape stability and required fields.
- E2E: HTTP API through running service, health check, final transfer.
- Infrastructure: runtime config, startup, and deployment validation.
- Evidence: no criterion counts unless produced by a real executed run.
