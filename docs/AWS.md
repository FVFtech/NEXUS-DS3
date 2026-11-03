
# AWS Deployment Plan

## Assumptions
- Single-region initial deployment.
- Separate AWS accounts for dev, staging, prod, and security/evidence are recommended, but the first deploy can begin with one non-production account.
- ECS/Fargate runs the API and console.
- RDS PostgreSQL stores authoritative state.
- S3 stores evidence with versioning enabled.
- KMS encrypts application secrets and evidence at rest.
- Secrets Manager stores runtime secrets.

## Network
- Application tasks in private subnets.
- Database in private subnets.
- Public ingress only through ALB.
- Explicit egress allowlist for provider endpoints.

## Recovery targets
- RPO: 15 minutes for nonproduction, to be tightened before production.
- RTO: 1 hour for nonproduction.

## Rollback
- Revert the ECS task definition.
- Roll back database migration if compatible.
- Disable traffic at ALB and drain tasks.
