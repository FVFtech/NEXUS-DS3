# Verification

- Validate the external dependency record and Phase 7 status snapshot: `python -m nexus.readiness --validate`.
- Run applicable [external readiness gates](docs/READINESS.md) for the exact target scope; record validation and local tests do not establish production readiness.

- Unit tests for math, idempotency, and permissions.
- Integration tests for intent lifecycle, duplicate receipts, and reconciliation.
- API tests for login, dashboard, and transfer endpoints.
- Infrastructure validation with Terraform plan.
- Manual review of audit trail and operator controls.
