# Architecture

Project Nexus separates **state**, **policy**, and **execution**.

## Planes
- Access plane: API, CLI, partner integration
- Policy plane: KYC/KYB, sanctions, limits, routing, approvals
- Canonical ledger plane: double-entry balances, holds, settlement, audit trail
- Settlement orchestration: state machine and retries
- Rail execution: bank and chain adapters
- Treasury: buffers, sweeps, liquidity routing

## Flow
1. Receive transfer intent
2. Run policy and compliance checks
3. Reserve funds on the ledger
4. Submit to the chosen rail
5. Confirm or fail the rail event
6. Finalize and reconcile

## State machine
`CREATED -> POLICY_CHECKING -> APPROVED -> FUNDS_RESERVED -> ROUTED -> SUBMITTED -> PENDING_CONFIRMATION -> FINALIZED`
with exception branches for `DENIED`, `FAILED`, and `EXCEPTION_REVIEW`.

## Additional rails
- Canton Network adapter models institutional token settlement and deterministic finality.
- Stellar adapter models fast cross-border asset transfer paths.
- All rails share the same reservation and finalization contract.
