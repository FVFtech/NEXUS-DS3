# NEXUS Terraform Baseline

This directory contains the AWS baseline for phase 7.

This baseline is not evidence of deployment or operational qualification. See the [Phase 7 report](../../docs/PHASE7_REPORT.md) and [external dependency register](../../docs/EXTERNAL_DEPENDENCIES.md). Before a separately authorized apply, retain passing `cloud-deployment` and `phase7-reliance` [gate checks](../../docs/READINESS.md) for the exact target scope, together with any additional gates required by the intended capabilities. Register validation alone does not permit apply.

The task definition now passes `var.environment` as `NEXUS_ENVIRONMENT`. The current local-simulation application rejects nonlocal runtime environments before initializing its SQLite database. This template change does not make RDS the application's backing store or qualify cloud operation; implement and qualify the intended runtime/storage/integrations before any nonlocal deployment. No apply was performed for this change.

## What it provisions
- VPC with public and private subnets
- ALB in public subnets
- ECS/Fargate service in private subnets
- RDS PostgreSQL in private subnets
- KMS keys for application and signing uses
- S3 evidence bucket with versioning and lifecycle retention
- SQS workflow queue for async delivery
- Secrets Manager placeholders for runtime secrets
- CloudWatch logging and basic WAF/HTTPS wiring

## Environment files
- `examples/dev.tfvars.example` is the template.
- Copy it to `dev.tfvars`, `staging.tfvars`, or `prod.tfvars` and replace placeholder values.
- Do not commit real secrets, passwords, tokens, or private keys.

## Suggested state handling
- Use an S3 backend with DynamoDB locking for shared environments.
- Keep state isolated per environment and account.
- Store backend settings in a non-secret `backend.hcl` file or equivalent CI config; do not hardcode credentials.

## Validation
```bash
terraform init -backend=false
terraform fmt -recursive
terraform validate
terraform plan -var-file=examples/dev.tfvars.example
```

If you use OpenTofu, substitute `tofu` for `terraform` in the same commands.

## Plan/apply flow
1. Populate the environment tfvars file.
2. Run `terraform init -backend=false` for local validation, or `terraform init -backend-config=backend.hcl` when using remote state.
3. Run `terraform fmt -recursive` and `terraform validate`.
4. Review `terraform plan -var-file=<env>.tfvars`.
5. Apply only after approval.

## Rollback
- Revert the ECS task definition to the last known good image.
- Keep schema changes backward-compatible when possible.
- Restore RDS from backup or PITR when schema rollback is unsafe.
- Disable ALB traffic and drain tasks before incompatible changes.
