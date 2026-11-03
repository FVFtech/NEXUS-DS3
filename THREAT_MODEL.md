# Threat Model

## Trust boundaries
- Browser/console input is untrusted.
- Session tokens must be verified server-side.
- Provider callbacks are untrusted and deduplicated.
- Admin actions require separate approval and audit.

## Key threats
- replay and duplicate message processing
- cross-tenant access
- stale policy or approval reuse
- audit tampering
- secret leakage
- custody confusion
- provider ambiguity and delayed settlement

## Controls
- idempotency keys
- audit events
- role-based authorization
- immutable journal entries
- explicit state transitions
- deterministic provider simulation and reconciliation
