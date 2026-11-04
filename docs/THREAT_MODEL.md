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

## Codebase ownership and repository control

FVF TECH owns this codebase. Only `FVFtech` and `FVF-GLOBAL` are authorized
ownership approvers. See [Ownership and control](../OWNERSHIP.md) for the review policy,
required GitHub settings, and current enforcement limitations.

Unauthorized modification of ownership notices, CODEOWNERS, review policies,
or CI configuration is a security threat. Require code-owner reviews, dismiss
stale approvals after changes, and prevent direct pushes and protection bypass.
Repository transfer and administrative permissions must remain under FVF TECH
control; source files alone cannot enforce these settings.
