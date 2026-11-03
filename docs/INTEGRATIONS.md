# Integration Prerequisite Matrix

## Baseline technologies
- Go 1.26.x or 1.27.x as a supported major line.
- PostgreSQL 17 or 18 on Amazon RDS for new builds.
- Durable workflow engine: Temporal Server or AWS Step Functions Standard.
- OpenAPI 3.1.x or 3.2.x for API contracts.
- OpenTelemetry Go with OTLP exporters.
- Amazon ECS/Fargate using the documented Linux platform family.
- SQS and EventBridge / EventBridge Pipes for buffering and routing.
- AWS KMS, Secrets Manager, and S3.
- Ethereum Sepolia testnet for blockchain integration testing.

## External integrations
- Payment rails or provider adapters must exist for any workflow that depends on them.
- Approved bank/provider access, credentials, and health checks are required before go-live.
- Blockchain adapters must be isolated behind an adapter boundary.

## Notes and limitations
- Temporal server upgrades are sequential; pin component compatibility.
- SQS is at-least-once, so consumers must be idempotent.
- ECS secret injection requires the correct Fargate platform version.
- S3 versioning is a bucket feature, not a service version line.
- Sepolia is a testnet, not production.
