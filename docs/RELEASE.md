
# Release Checklist

1. Run unit/integration tests.
2. Render OpenAPI spec.
3. Render Terraform plan for the target environment.
4. Confirm no secrets in config or logs.
5. Confirm audit, authorization, and reconciliation checks are green.
6. Tag release and publish artifact bundle.
7. Verify the repository URL and PR target match the current GitHub repo name before release.
