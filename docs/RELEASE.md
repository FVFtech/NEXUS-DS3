
# Release Checklist

Validate the external dependency register and Phase 7 snapshot with `python -m nexus.readiness --validate`. Before any deployment, issuance, production enablement, investor-brief distribution or affected market claim, run and retain every applicable [readiness gate](READINESS.md) for the exact account/tenant/network, artifact version and jurisdiction. An unmet or invalid check stops that capability. A green package build or tag does not qualify an external capability or authorize deployment or distribution of investor materials.

1. Run unit/integration tests.
2. Render OpenAPI spec.
3. Render Terraform plan for the target environment.
4. Confirm no secrets in config or logs.
5. Confirm audit, authorization, and reconciliation checks are green.
6. Tag release and publish artifact bundle.
7. Verify the repository URL and PR target match the current GitHub repo name before release.
