
# AWS Deployment Plan

## Baseline architecture
- Single-region, single-primary deployment.
- Separate AWS accounts for nonproduction, production, and security/evidence are recommended for promotion and blast-radius separation.
- ECS/Fargate runs API, worker, and console services.
- RDS PostgreSQL stores authoritative state.
- S3 stores evidence with versioning, encryption, and retention controls.
- KMS governs application, evidence, and signing keys.
- Secrets Manager stores runtime secrets and bootstrap credentials.

## Region and network assumptions
- Start in one region with two AZs.
- Place application tasks in private subnets.
- Place the database in private subnets.
- Expose public ingress only through an ALB.
- Use explicit egress allowlists for provider and dependency access.
- Use separate security groups for ALB, app, and database tiers.

## Data and durability
- Use PostgreSQL 17.x or current RDS-supported equivalent.
- Use WAL/PITR backups with retention tuned per environment.
- Keep migration and runtime identities separate.
- Use connection pooling where traffic or concurrency requires it; add a pooler only if operational evidence shows a need.

## Workflow and integration transport
- Use SQS for isolated durable queues where ordering is not required.
- Use EventBridge where fan-out, event routing, or decoupled integration is the better fit.
- Prefer managed queues over custom brokers unless a concrete requirement exists.

## Security and signing
- Keep signing workloads isolated from general application runtime.
- Apply least-privilege IAM roles to task execution, runtime, migration, evidence write, and signing paths.
- Rotate secrets on a documented schedule.

## Recovery targets
- Nonproduction RPO: 15 minutes.
- Nonproduction RTO: 1 hour.
- Tighten both before production go-live.
- Treat production targets as a release gate and document them in the runbook before launch.

## Capacity and scaling
- Start with one desired task count per service in nonproduction.
- Increase only after load testing demonstrates the need.
- Avoid multi-region active-active and Kubernetes until a measured requirement exists.

## Rollback
- Revert the ECS task definition to the previous image digest.
- Roll back the last compatible database migration if needed.
- Disable ALB traffic and drain tasks before applying incompatible changes.
- Restore from backup or PITR when schema rollback is not safe.

## Validation
- `terraform init -backend=false`
- `terraform fmt -recursive`
- `terraform validate`
- `terraform plan -var-file=examples/dev.tfvars.example`

