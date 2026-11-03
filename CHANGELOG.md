# Changelog

## 0.2.0-rc.1 — 2026-11-03

Release candidate for institutional control remediation. Live financial execution remains disabled pending external qualification.

### Fixed

- Duplicate provider-command submission on retry and unsafe external calls inside database transactions.
- Negative/noninteger money, policy-block overrides, missing or expired approval envelopes, and cross-institution authorization gaps.
- Reconciliation without settlement evidence, unresolved held reservations, unsafe cancellation, and mutable journal evidence.
- Revoked-session acceptance and the missing ASGI container entry point.
- PostgreSQL test connection options now percent-encode spaces correctly instead of passing literal plus signs to the server.

### Added

- PostgreSQL schema/runtime-grant preparation, OIDC bearer verification, locked dependencies, hardened container/IaC and real PostgreSQL CI checks.
- Audited payment suspension, independent administrator resumption, independently approved limits and policy-change invalidation.
- Retry-safe outbox delivery, transactional inbox deduplication and deterministic audit/journal export with conflict detection.
- Read-only container startup verification and OpenAPI definitions for operational controls.
- CI-gated annotated release tags; existing tags are never moved.

### Qualification

- Local control suite: 114 passed; eight PostgreSQL tests skipped locally. Initial remote PostgreSQL execution exposed the test-URL encoding defect corrected in this candidate.
- Real provider contracts, bank/screening integrations, independent custody/archive controls, security review and cloud recovery qualification remain required. This version is not production-qualified.
